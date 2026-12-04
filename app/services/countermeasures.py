"""Countermeasure planner: from an astronaut's health status + the cabin to a protocol and a supply check.

Pure logic, no web code and no real clock (the caller passes the simulated time).
Parts: Catalog (the 5 protocols + their instructions), Inventory (stock and reservations), rules (which protocol
fits), plan_for_crew (ranking, scarcity, Earth escalation), and TaskLedger (what was sent / done / used, and when
it may repeat). Everything that mutates stock goes through one lock, and can be saved to / loaded from a dict.
"""
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from app.config import (
    CM01_MAX_WORSENING_METRICS, CM03_MIN_WORSENING_METRICS, CM05_MIN_WORSENING_METRICS,
    DAY_LIGHTING_FIRST_HOUR, DAY_LIGHTING_LAST_HOUR, ESCALATE_WHEN_BLOCKED, NORMAL_RADIATION_USV_H,
    PLANNER_WORSENING_Z, PROTOCOL_MIN_STATUS, PROTOCOL_PRIORITY, PROTOCOL_REPEAT_AFTER_HOURS,
    RADIATION_TRIGGER_USV_H,
)
from app.schemas import HourlyHealthStatus
from app.services.triage import ADVISORY, CRITICAL, NOMINAL

STATUS_RANK = {NOMINAL: 0, ADVISORY: 1, CRITICAL: 2}
HR, HRV, SLEEP, TEMP = "heart_rate_bpm", "hrv_rmssd_ms", "sleep_hours_last_24h", "core_temp_c"
SHORT_NAME = {"heart_rate_bpm": "heart rate", "hrv_rmssd_ms": "HRV", "bp_systolic_mmhg": "systolic BP",
              "spo2_pct": "SpO2", "core_temp_c": "temperature", "sleep_hours_last_24h": "sleep"}
CUSTOM = "custom"                      # protocol id of a recommendation a surgeon wrote by hand


class InsufficientSupply(Exception):
    pass


class UnknownSupply(Exception):
    pass


def iso(moment: datetime | None) -> str | None:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ") if moment else None


def parse_iso(text: str | None) -> datetime | None:
    if not text:
        return None
    from app.services.simclock import parse_utc
    return parse_utc(text)


# ====================================================================== catalog
@dataclass(frozen=True)
class Countermeasure:
    id: str                     # "CM-01" ... "CM-05"
    name: str
    indication: str
    resource: str | None        # inventory item it uses, or None
    units_per_use: int = 0
    how: str = ""               # plain instructions shown to the astronaut on the task


# Instructions the astronaut sees (the mentor's JSON has no "how" field). Simulated decision support, not a prescription.
CM_HOW = {
    "CM-01": "Use blue-enriched cabin light during your day block and switch to warm, dim light 2 hours before sleep. "
             "Move your sleep block to the new schedule tonight and keep your sleep area dark and quiet.",
    "CM-02": "Dissolve the electrolyte packs in water: one now and one in about 4 hours. Sip steadily and rest. "
             "Log how many packs you really used.",
    "CM-03": "Stand down from EVA and hard exercise for the next 24 hours. Take a full rest block and report any new symptoms.",
    "CM-04": "Move to the storm shelter now and stay there until the crew is told to leave. Take the radioprotectant dose "
             "as instructed and log it.",
    "CM-05": "Start the targeted bio-protocol (one course) as directed and report symptoms every 6 hours. "
             "This is simulated decision support, not a prescription.",
}

# Fallback copy of the mentor's JSON (same ids, names, indications, resources, units_per_use, stock).
# The app normally loads the real file with load_catalog_and_stock() below.
DEFAULT_CATALOG = {c.id: c for c in [
    Countermeasure("CM-01", "Circadian Blue-Enriched Lighting & Sleep Shift", "Circadian_Sleep_Debt", None, 0, CM_HOW["CM-01"]),
    Countermeasure("CM-02", "Oral Electrolyte & Isotonic Hydration Protocol", "Autonomic_Dehydration_Drift",
                   "electrolyte_packs", 2, CM_HOW["CM-02"]),
    Countermeasure("CM-03", "EVA Stand-Down & Rest Reallocation", "Systemic_Fatigue_Or_Early_Inflammation", None, 0, CM_HOW["CM-03"]),
    Countermeasure("CM-04", "Storm Shelter Relocation & Radioprotectant Protocol", "Elevated_Radiation_Exposure",
                   "radioprotectant_doses", 1, CM_HOW["CM-04"]),
    Countermeasure("CM-05", "Targeted Broad-Spectrum Bio-Protocol", "Critical_Multivariate_Drift",
                   "antimicrobial_courses", 1, CM_HOW["CM-05"]),
]}
DEFAULT_STOCK = {"electrolyte_packs": 14, "radioprotectant_doses": 6, "antimicrobial_courses": 2,
                 "iv_hydration_kits": 3}


def load_catalog_and_stock(path) -> tuple[dict[str, Countermeasure], dict[str, int]]:
    """Read countermeasures_inventory_and_links.json (keys: permitted_countermeasures, shipboard_inventory)."""
    import json
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    catalog = {c["action_id"]: Countermeasure(c["action_id"], c["name"], c["indication"], c["required_resource"],
                                              c["units_per_use"], c.get("how") or CM_HOW.get(c["action_id"], ""))
               for c in data["permitted_countermeasures"]}
    return catalog, dict(data["shipboard_inventory"])


UNLINKED_ITEMS = {"iv_hydration_kits"}      # no countermeasure uses it (shown in the inventory, never recommended)


def normalize_used(used) -> dict[str, int] | None:
    """Accept None, {item: qty} or [{item, qty}] (what the frontend sends) and return {item: qty} (or None)."""
    if used is None:
        return None
    pairs = used.items() if isinstance(used, dict) else [(u["item"], u.get("qty", 0)) for u in used]
    out: dict[str, int] = {}
    for item, qty in pairs:
        if not isinstance(qty, int) or isinstance(qty, bool) or qty < 0:
            raise ValueError(f"Quantity for {item} must be a whole number, 0 or more.")
        if qty:
            out[item] = out.get(item, 0) + qty
    return out


# ====================================================================== inventory
class Inventory:
    """Stock on board. `reserved` = promised to protocols that were SENT but not yet DONE.

    free = stock - reserved. Stock only drops when the astronaut presses Done (commit).
    All changes take `self.lock` (an RLock shared with the ledger) because FastAPI runs sync routes in threads.
    """

    def __init__(self, stock: dict[str, int] | None = None):
        self.lock = threading.RLock()
        self.initial = dict(stock or DEFAULT_STOCK)
        self.stock = dict(self.initial)
        self.reserved = {item: 0 for item in self.stock}

    def _known(self, item: str) -> None:
        if item not in self.stock:
            raise UnknownSupply(f"Unknown supply {item}.")

    def free(self, item: str) -> int:
        self._known(item)
        return self.stock[item] - self.reserved[item]

    def reserve(self, item: str, quantity: int) -> None:
        self.reserve_many([(item, quantity)])

    def reserve_many(self, items: list[tuple[str, int]]) -> None:
        """All or nothing."""
        with self.lock:
            need: dict[str, int] = {}
            for item, quantity in items:
                self._known(item)
                need[item] = need.get(item, 0) + quantity
            for item, quantity in need.items():
                if quantity > self.free(item):
                    raise InsufficientSupply(f"Only {self.free(item)} {item.replace('_', ' ')} free, {quantity} needed.")
            for item, quantity in need.items():
                self.reserved[item] += quantity

    def release(self, item: str, quantity: int) -> None:
        with self.lock:
            self.reserved[item] = max(0, self.reserved[item] - quantity)

    def check_use(self, used: dict[str, int]) -> None:
        """Raise if any item is unknown or above physical stock (nothing is changed)."""
        for item, quantity in used.items():
            self._known(item)
            if quantity > self.stock[item]:
                raise InsufficientSupply(f"Only {self.stock[item]} {item.replace('_', ' ')} left. You entered {quantity}.")

    def commit(self, item: str, quantity: int, reserved_quantity: int = 0) -> None:
        """The astronaut really used `quantity` (of which `reserved_quantity` had been reserved)."""
        with self.lock:
            self.check_use({item: quantity})
            self.release(item, reserved_quantity)
            self.stock[item] -= quantity

    def reset(self) -> None:
        with self.lock:
            self.stock = dict(self.initial)
            self.reserved = {item: 0 for item in self.stock}

    def snapshot(self) -> list[dict]:
        """`remaining` = stock minus what is promised to open tasks (what the planner may still recommend).
        `stock` = physical stock on board (the most an astronaut may log as used, since their own task's
        reservation is part of `reserved`)."""
        with self.lock:
            return [{"item": item, "initial": self.initial[item], "total": self.initial[item], "stock": self.stock[item],
                     "reserved": self.reserved[item], "remaining": self.free(item), "free": self.free(item),
                     "linked": item not in UNLINKED_ITEMS} for item in self.stock]

    def to_dict(self) -> dict:
        return {"stock": dict(self.stock), "reserved": dict(self.reserved)}

    def load(self, data: dict) -> None:
        with self.lock:
            for item in self.stock:
                self.stock[item] = int(data.get("stock", {}).get(item, self.stock[item]))
                self.reserved[item] = int(data.get("reserved", {}).get(item, 0))


# ====================================================================== cabin
@dataclass
class CabinContext:
    radiation_usv_h: float = NORMAL_RADIATION_USV_H
    lighting_mode: str | None = None          # "DAY_BLUE_ENRICHED" / "NIGHT_RED_DIM"; None = derive from the hour


def lighting_for(moment: datetime) -> str:
    daytime = DAY_LIGHTING_FIRST_HOUR <= moment.hour <= DAY_LIGHTING_LAST_HOUR
    return "DAY_BLUE_ENRICHED" if daytime else "NIGHT_RED_DIM"


# ====================================================================== rules: which protocol fits
def worsening_metrics(z_scores: dict[str, float]) -> dict[str, float]:
    return {m: z for m, z in z_scores.items() if z >= PLANNER_WORSENING_Z}


def describe_metric(metric: str, status: HourlyHealthStatus, z_score: float | None = None) -> str:
    """e.g. "HRV 29 vs personal 51 (-43%, 3.0 SD)". The SD part keeps tiny-but-unusual changes (SpO2) honest."""
    value, mean = status.metric_values.get(metric), status.baseline_mean.get(metric)
    if value is None or not mean:
        return SHORT_NAME[metric]
    spread = f", {z_score:.1f} SD" if z_score is not None else ""
    return f"{SHORT_NAME[metric]} {value:g} vs personal {mean:g} ({(value - mean) / mean * 100:+.0f}%{spread})"


def matching_protocols(status: HourlyHealthStatus, z_scores: dict[str, float],
                       cabin: CabinContext, moment: datetime) -> dict[str, str]:
    """{protocol id: why it fits}, for every protocol whose rule matches. Order is NOT priority."""
    matches = {}
    bad = worsening_metrics(z_scores)
    not_nominal = STATUS_RANK[status.status] >= STATUS_RANK[ADVISORY]

    if cabin.radiation_usv_h >= RADIATION_TRIGGER_USV_H:
        matches["CM-04"] = (f"Ambient radiation is {cabin.radiation_usv_h:g} µSv/h, above the "
                            f"{RADIATION_TRIGGER_USV_H:g} storm trigger (normal is about {NORMAL_RADIATION_USV_H:g}).")
    if not_nominal and len(bad) >= CM03_MIN_WORSENING_METRICS and ({HRV, TEMP} & set(bad)):
        matches["CM-03"] = ("Several vitals are drifting together: "
                            + ", ".join(describe_metric(m, status, bad[m]) for m in sorted(bad, key=bad.get, reverse=True)[:3]) + ".")
    if status.status == CRITICAL and len(bad) >= CM05_MIN_WORSENING_METRICS:
        matches["CM-05"] = f"Critical status with {len(bad)} of 6 vitals worsening together (drift score {status.drift_score:g})."
    if not_nominal and {HR, HRV} <= set(bad) and SLEEP not in bad and TEMP not in bad:
        matches["CM-02"] = (f"{describe_metric(HR, status, bad[HR])} and {describe_metric(HRV, status, bad[HRV])} "
                            "with sleep and temperature normal fit fluid stress.")
    if not_nominal and SLEEP in bad and len(bad) <= CM01_MAX_WORSENING_METRICS:
        matches["CM-01"] = f"Sleep is the main problem ({describe_metric(SLEEP, status, bad[SLEEP])}) and little else has moved."
    return matches


def minimum_status_ok(protocol_id: str, status_name: str) -> bool:
    needed = PROTOCOL_MIN_STATUS.get(protocol_id)
    return needed is None or STATUS_RANK[status_name] >= STATUS_RANK[needed]


# ====================================================================== tasks (sent / done / used)
@dataclass
class Task:
    id: str
    crew_id: str
    protocol: str                     # "CM-01".."CM-05" or "custom"
    status: str                       # "open" | "done" | "cancelled"
    supplies: list[tuple[str, int]]   # (item, quantity) reserved for it
    sent_at: datetime
    done_at: datetime | None = None
    assigned_by: str = "System"
    label: str = ""
    how: str = ""
    why: str = ""
    note: str = ""
    not_done_at: datetime | None = None
    is_recommendation: bool = False

    def as_api(self) -> dict:
        """The shape the frontend reads (README: GET /crew/{id}/tasks)."""
        return {"id": self.id, "astronaut_id": self.crew_id, "protocol": self.protocol, "label": self.label,
                "how": self.how, "why": self.why, "supplies": [{"item": i, "needed": q} for i, q in self.supplies],
                "status": self.status, "assigned_by": self.assigned_by, "note": self.note,
                "is_recommendation": self.is_recommendation, "created_at": iso(self.sent_at),
                "done_at": iso(self.done_at), "not_done_at": iso(self.not_done_at)}


class TaskLedger:
    def __init__(self, catalog: dict[str, Countermeasure], inventory: Inventory):
        self.catalog, self.inventory = catalog, inventory
        self.lock = inventory.lock
        self.tasks: dict[str, Task] = {}
        self.usage: list[dict] = []           # newest first: what the crew really used
        self._counter = 0
        self._usage_counter = 0

    # ------------------------------------------------------------------ send
    def _next_task_id(self) -> str:
        self._counter += 1
        return f"T-{self._counter}"

    def send(self, crew_id: str, protocol: str, moment: datetime, assigned_by: str = "System",
             note: str = "", why: str = "", is_recommendation: bool = False) -> Task:
        """Send a protocol to an astronaut: reserves its supplies (stock only drops on Done)."""
        with self.lock:
            if protocol not in self.catalog:
                raise KeyError(f"unknown protocol {protocol}")
            if self.open_task(crew_id, protocol):
                raise ValueError(f"{protocol} is already waiting for {crew_id}")
            measure = self.catalog[protocol]
            supplies = [(measure.resource, measure.units_per_use)] if measure.resource and measure.units_per_use else []
            self.inventory.reserve_many(supplies)            # raises InsufficientSupply, reserving nothing
            task = Task(self._next_task_id(), crew_id, protocol, "open", supplies, moment, assigned_by=assigned_by,
                        label=measure.name, how=measure.how, why=why or measure.indication.replace("_", " "),
                        note=note.strip(), is_recommendation=is_recommendation)
            self.tasks[task.id] = task
            return task

    def send_custom(self, crew_id: str, title: str, text: str, supplies: list[dict], moment: datetime,
                    assigned_by: str = "System") -> Task:
        """A recommendation the surgeon wrote by hand. Same Done / stock path as a catalog protocol."""
        title, text = (title or "").strip(), (text or "").strip()
        if not title or not text:
            raise ValueError("Write a title and what the astronaut should do.")
        wanted = [(s["item"], int(s["needed"])) for s in supplies or [] if int(s["needed"]) > 0]
        with self.lock:
            self.inventory.reserve_many(wanted)
            task = Task(self._next_task_id(), crew_id, CUSTOM, "open", wanted, moment, assigned_by=assigned_by,
                        label=title, how=text, why="Written by the surgeon.")
            self.tasks[task.id] = task
            return task

    # ------------------------------------------------------------------ done / use
    def _log(self, crew_id: str, item: str, qty: int, moment: datetime, protocol: str | None, task_id: str | None) -> None:
        self._usage_counter += 1
        self.usage.insert(0, {"id": f"U-{self._usage_counter}", "at": iso(moment), "astronaut_id": crew_id,
                              "name": crew_id, "item": item, "qty": qty, "protocol": protocol, "task_id": task_id})

    def complete(self, task_id: str, moment: datetime, used=None) -> tuple[Task, list[dict]]:
        """The astronaut pressed Done. `used` = what was really used (default: what was reserved).
        Validated first, then applied, so a bad quantity changes nothing. Returns (task, [{item, qty}] removed)."""
        with self.lock:
            task = self._open(task_id)
            reserved = dict(task.supplies)
            used = normalize_used(used)
            used = reserved if used is None else used
            self.inventory.check_use(used)
            for item in set(used) | set(reserved):
                self.inventory.commit(item, used.get(item, 0), reserved.get(item, 0))
            for item, qty in used.items():
                self._log(task.crew_id, item, qty, moment, task.protocol, task.id)
            task.status, task.done_at = "done", moment
            return task, [{"item": i, "qty": q} for i, q in used.items()]

    def mark_not_done(self, task_id: str, moment: datetime) -> Task:
        """Close a task without recording use; release any supplies reserved for it."""
        with self.lock:
            task = self._open(task_id)
            for item, quantity in task.supplies:
                self.inventory.release(item, quantity)
            task.status, task.not_done_at = "not_done", moment
            return task

    def log_use(self, crew_id: str, used, moment: datetime) -> list[dict]:
        """Supplies used with no task behind them (POST /supplies/use)."""
        with self.lock:
            used = normalize_used(used) or {}
            self.inventory.check_use(used)
            for item, qty in used.items():
                self.inventory.commit(item, qty)
                self._log(crew_id, item, qty, moment, None, None)
            return [{"item": i, "qty": q} for i, q in used.items()]

    def cancel(self, task_id: str) -> Task:
        with self.lock:
            task = self._open(task_id)
            for item, quantity in task.supplies:
                self.inventory.release(item, quantity)
            task.status = "cancelled"
            return task

    # ------------------------------------------------------------------ queries
    def open_task(self, crew_id: str, protocol: str) -> Task | None:
        return next((t for t in self.tasks.values()
                     if t.crew_id == crew_id and t.protocol == protocol and t.status == "open"), None)

    def tasks_for(self, crew_id: str) -> list[dict]:
        """Open first, then the rest, oldest first inside each group (what the astronaut's My day page reads)."""
        mine = [t for t in self.tasks.values() if t.crew_id == crew_id and t.status != "cancelled"]
        return [t.as_api() for t in sorted(mine, key=lambda t: (t.status != "open", t.sent_at))]

    def attending(self, crew_id: str) -> dict | None:
        """The surgeon who last sent an open action (tasks sent by "System" are ignored)."""
        open_ = [t for t in self.tasks.values() if t.crew_id == crew_id and t.status == "open"
                 and t.assigned_by != "System" and not t.is_recommendation]
        if not open_:
            return None
        last = max(open_, key=lambda t: t.sent_at)
        return {"name": last.assigned_by, "open_actions": sum(t.assigned_by == last.assigned_by for t in open_),
                "since": iso(last.sent_at)}

    def cooling_down(self, crew_id: str, protocol: str, moment: datetime) -> bool:
        """True while the protocol was done too recently to recommend again (or never repeats)."""
        resolved = [t.done_at if t.status == "done" else t.not_done_at for t in self.tasks.values()
                    if t.crew_id == crew_id and t.protocol == protocol and t.status in {"done", "not_done"}]
        resolved = [when for when in resolved if when is not None]
        if not resolved:
            return False
        wait_hours = PROTOCOL_REPEAT_AFTER_HOURS.get(protocol)
        return wait_hours is None or moment < max(resolved) + timedelta(hours=wait_hours)

    def _open(self, task_id: str) -> Task:
        task = self.tasks.get(task_id)
        if task is None or task.status != "open":
            raise KeyError(f"no open task {task_id}")
        return task

    # ------------------------------------------------------------------ reset / save
    def reset(self) -> None:
        with self.lock:
            self.tasks.clear()
            self.usage.clear()
            self._counter = self._usage_counter = 0

    def to_dict(self) -> dict:
        with self.lock:
            return {"counter": self._counter, "usage_counter": self._usage_counter, "usage": list(self.usage),
                    "tasks": [{"id": t.id, "crew_id": t.crew_id, "protocol": t.protocol, "status": t.status,
                               "supplies": [list(s) for s in t.supplies], "sent_at": iso(t.sent_at),
                               "done_at": iso(t.done_at), "assigned_by": t.assigned_by, "label": t.label,
                               "how": t.how, "why": t.why, "note": t.note,
                               "not_done_at": iso(t.not_done_at), "is_recommendation": t.is_recommendation}
                              for t in self.tasks.values()]}

    def load(self, data: dict) -> None:
        with self.lock:
            self.reset()
            self._counter, self._usage_counter = data.get("counter", 0), data.get("usage_counter", 0)
            self.usage = list(data.get("usage", []))
            for t in data.get("tasks", []):
                self.tasks[t["id"]] = Task(t["id"], t["crew_id"], t["protocol"], t["status"],
                                           [(i, q) for i, q in t["supplies"]], parse_iso(t["sent_at"]),
                                           parse_iso(t.get("done_at")), t.get("assigned_by", "System"), t.get("label", ""),
                                           t.get("how", ""), t.get("why", ""), t.get("note", ""),
                                           parse_iso(t.get("not_done_at")), t.get("is_recommendation", False))


# ====================================================================== the plan
def earth_escalation(crew_id: str, protocol: Countermeasure, reason: str, moment: datetime) -> dict:
    """What to tell Earth when a needed protocol cannot be done on board (the DTN owner turns it into a packet).
    `key` is stable, so the DTN owner can drop repeats: the plan is recomputed on every poll."""
    return {"kind": "SUPPLY_ESCALATION", "priority": "Critical", "crew_id": crew_id, "protocol": protocol.id,
            "key": f"ESC-{crew_id}-{protocol.id}", "created_at": iso(moment),
            "summary": f"{crew_id} needs {protocol.id} ({protocol.name}) but supplies are exhausted. {reason}"}


def plan_for_crew(statuses: list[HourlyHealthStatus], pattern_z: dict[str, dict[str, float]],
                  cabin: CabinContext, catalog: dict[str, Countermeasure], inventory: Inventory,
                  ledger: TaskLedger, moment: datetime) -> dict:
    """Recommendations for the whole crew, most critical astronaut first.

    `pattern_z[crew_id]` = the latest non-empty z-scores (the 15:00 gap rows carry none).
    Scarcity: astronauts are served in order (Critical before Advisory, then higher drift score). Within
    this pass an earlier astronaut's recommended supplies are held back from the later ones, so the last
    course is never offered twice. Nothing is deducted: only send + Done change the inventory.
    """
    held: dict[str, int] = {}
    plan, escalations = {}, []
    ordered = sorted(statuses, key=lambda s: (-STATUS_RANK[s.status], -s.drift_score, s.crew_id))
    for rank, status in enumerate(ordered, start=1):
        matches = matching_protocols(status, pattern_z.get(status.crew_id, {}), cabin, moment)
        candidates = [p for p in PROTOCOL_PRIORITY if p in matches and p in catalog and minimum_status_ok(p, status.status)
                      and not ledger.open_task(status.crew_id, p) and not ledger.cooling_down(status.crew_id, p, moment)]
        recommendations = []
        for protocol_id in candidates:
            measure = catalog[protocol_id]
            supplies = [{"item": measure.resource, "needed": measure.units_per_use,
                         "remaining": inventory.free(measure.resource) - held.get(measure.resource, 0)}] \
                if measure.resource and measure.units_per_use else []
            short = next((s for s in supplies if s["remaining"] < s["needed"]), None)
            reason = matches[protocol_id]
            if protocol_id == "CM-01":
                reason += f" Cabin lighting is now {cabin.lighting_mode or lighting_for(moment)}."
            recommendations.append({
                "protocol": protocol_id, "label": measure.name, "indication": measure.indication,
                "fits_reason": reason, "supplies": supplies, "available": short is None,
                "blocked_reason": None if short is None else
                f"{short['item'].replace('_', ' ')}: {max(short['remaining'], 0)} left, {short['needed']} needed"
                + (" (the rest is recommended for a more critical astronaut)" if held.get(short["item"]) else "."),
                "alternative": None, "escalate_to_earth": False})
            if short is None:
                for s in supplies:
                    held[s["item"]] = held.get(s["item"], 0) + s["needed"]
        free_options = [r for r in recommendations if r["available"]]
        for r in recommendations:
            if not r["available"]:
                r["alternative"] = next((o["label"] for o in free_options if not o["supplies"]), None)
                # Decision recorded by Rym: CM-05 with no courses left -> Earth. CM-04 follows the same rule (config).
                # Also when the last units are held for a more critical astronaut: this one still cannot be served on board.
                if r["protocol"] in ESCALATE_WHEN_BLOCKED:
                    r["escalate_to_earth"] = True
                    escalations.append(earth_escalation(status.crew_id, catalog[r["protocol"]], r["blocked_reason"], moment))
        plan[status.crew_id] = {"status": status.status, "rank": rank, "drift_score": status.drift_score,
                                "recommendations": recommendations}
    return {"sim_time": iso(moment), "cabin_radiation_usv_h": cabin.radiation_usv_h,
            "crew": plan, "earth_escalations": escalations}
