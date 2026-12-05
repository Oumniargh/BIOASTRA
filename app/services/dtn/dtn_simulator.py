from pathlib import Path

from app.services.dtn.packet_loader import PacketLoader
from app.services.dtn.priority_queue import PriorityQueue
from app.services.dtn.contact_manager import ContactManager
from app.services.dtn.transmission_manager import TransmissionManager
from app.services.dtn.blackout_manager import BlackoutManager
from app.services.dtn.noaa_swpc_provider import NoaaSwpcProvider
from app.services.dtn.packet_store import PacketStore


class DTNSimulator:
    """Single-hop store-and-forward simulator using QUEUED/ACKNOWLEDGED only."""

    def __init__(
        self, csv_path, config, contact_windows, time_step=1.0,
        ack_policy=None, blackout_manager=None, blackout_intervals=None,
        blackout_provider=None, link_context=None, packet_store=None,
        storage_path=None
    ):
        self.csv_path = Path(csv_path)
        self.config = config
        self.time_step = float(time_step)
        if self.time_step <= 0:
            raise ValueError("time_step must be positive")

        self.packet_loader = PacketLoader(self.csv_path)
        self.priority_queue = PriorityQueue()
        self.contact_manager = ContactManager(contact_windows)
        self.transmission_manager = TransmissionManager(config, self.contact_manager)
        self.ack_policy = ack_policy or (lambda packet, attempt_number: True)
        if blackout_provider is None and config.enable_noaa_blackouts:
            blackout_provider = NoaaSwpcProvider(
                cache_seconds=config.noaa_cache_seconds
            )
        self.blackout_manager = blackout_manager or BlackoutManager(
            scheduled_intervals=blackout_intervals,
            external_provider=blackout_provider,
            minimum_external_severity=config.noaa_minimum_severity,
        )
        self.link_context = link_context
        # Durable by default; tests can isolate state with a temporary CSV path
        # or inject an in-memory-compatible PacketStore implementation.
        self.packet_store = packet_store or PacketStore(
            storage_path or self.csv_path.with_suffix(".dtn.sqlite3")
        )

        self.current_time = 0.0
        self.all_packets = []
        self.selected_packets = []
        self.active_packets = {}
        self.retry_not_before = {}
        self.expired_packets = []
        self.simulation_events = []
        self._capacity_blocked_ids = set()

    def load_and_select_packets(self):
        self.all_packets = self.packet_loader.load_packets()
        selected = []
        for source_packet in self.all_packets:
            if source_packet.historical_status != "QUEUED":
                continue
            # Restore persisted sender state after a process restart.
            packet = self.packet_store.get_packet(source_packet.packet_id)
            selected.append(packet if packet is not None else source_packet)
        priority_rank = {"CRITICAL": 0, "ADVISORY": 1, "ROUTINE": 2}
        self.selected_packets = sorted(
            selected, key=lambda packet: (packet.t_s, priority_rank[packet.priority])
        )
        self.retry_not_before = {
            packet.packet_id: packet.retry_not_before
            for packet in self.selected_packets if packet.retry_not_before > 0
        }
        return self.selected_packets

    def admit_arriving_packets(self):
        for index, packet in enumerate(self.selected_packets):
            if packet.packet_id in self.active_packets:
                continue
            if packet.status == "ACKNOWLEDGED" or packet.retention_expired:
                continue
            if packet.t_s > self.current_time:
                continue

            already_stored = self.packet_store.get_packet(packet.packet_id)
            if already_stored is None:
                used = self.packet_store.pending_bytes()
                reserved_for_critical = 0
                if packet.priority != "CRITICAL":
                    reserved_for_critical = sum(
                        candidate.payload_bytes
                        for candidate in self.selected_packets
                        if candidate.priority == "CRITICAL"
                        and candidate.packet_id not in self.active_packets
                        and candidate.status == "QUEUED"
                        and not candidate.retention_expired
                        and self.packet_store.get_packet(candidate.packet_id) is None
                    )
                    reserved_for_critical = min(
                        reserved_for_critical, self.config.storage_capacity_bytes
                    )
                if used + packet.payload_bytes + reserved_for_critical > self.config.storage_capacity_bytes:
                    if packet.packet_id not in self._capacity_blocked_ids:
                        self.simulation_events.append({
                            "time": self.current_time,
                            "event": "STORAGE_CAPACITY_BLOCKED",
                            "packet_id": packet.packet_id,
                            "used_bytes": used,
                            "capacity_bytes": self.config.storage_capacity_bytes,
                        })
                        self._capacity_blocked_ids.add(packet.packet_id)
                    continue
                packet.reset_for_replay()
                packet.initialize_ttl(self.config.packet_ttl_seconds)
                packet.decrease_ttl(max(0.0, self.current_time - packet.t_s))
                self.packet_store.save_packet(packet)
            else:
                packet = already_stored
                self.selected_packets[index] = packet

            self.active_packets[packet.packet_id] = packet
            self.simulation_events.append({
                "time": self.current_time,
                "event": "PACKET_STORED",
                "packet_id": packet.packet_id,
            })
            if packet.retention_expired:
                self.expired_packets.append(packet)
            else:
                self.priority_queue.add_packet(packet)

    def advance_time(self, new_time):
        elapsed = new_time - self.current_time
        if elapsed < 0:
            raise ValueError("Simulation time cannot move backwards")
        if elapsed == 0:
            return
        for packet in self.active_packets.values():
            if packet.status == "QUEUED" and packet.decrease_ttl(elapsed):
                self.expired_packets.append(packet)
                self.retry_not_before.pop(packet.packet_id, None)
                packet.retry_not_before = 0.0
                self.simulation_events.append({
                    "time": new_time,
                    "event": "RETENTION_EXPIRED",
                    "packet_id": packet.packet_id,
                })
            self.packet_store.save_packet(packet)
        self.current_time = new_time
        self.packet_store.save_simulation_time(self.current_time)

    def _next_queued_packet(self):
        deferred = []
        selected = None
        while not self.priority_queue.is_empty():
            packet = self.priority_queue.get_next_packet()
            if packet.status != "QUEUED" or packet.retention_expired:
                continue
            if self.retry_not_before.get(packet.packet_id, 0.0) > self.current_time:
                deferred.append(packet)
                continue
            selected = packet
            break
        for packet in deferred:
            self.priority_queue.add_packet(packet)
        return selected

    def _next_event_time(self, simulation_end):
        candidates = [
            packet.t_s for packet in self.selected_packets
            if packet.packet_id not in self.active_packets and packet.t_s > self.current_time
        ]
        blackout_change = self.blackout_manager.next_scheduled_change_after(self.current_time)
        if blackout_change is not None:
            candidates.append(blackout_change)
        for start, end in self.contact_manager.contact_windows:
            if start > self.current_time:
                candidates.append(start)
            if end > self.current_time and end != float("inf"):
                candidates.append(end)
        candidates.extend(
            retry_time for retry_time in self.retry_not_before.values()
            if retry_time > self.current_time
        )
        candidates.extend(
            self.current_time + packet.ttl_remaining
            for packet in self.active_packets.values()
            if packet.status == "QUEUED" and not packet.retention_expired
            and packet.ttl_remaining is not None and packet.ttl_remaining > 0
        )
        candidates = [value for value in candidates if self.current_time < value <= simulation_end]
        return min(candidates) if candidates else simulation_end

    def _attempt_transmission(self, packet):
        duration = self.transmission_manager.transmission_duration(packet)
        if not self.blackout_manager.can_transmit(
            self.current_time, duration, self.link_context
        ):
            self.priority_queue.add_packet(packet)
            return False
        attempt_number = packet.retransmit_count + 1
        ack_received = bool(self.ack_policy(packet, attempt_number))
        result = self.transmission_manager.transmit_packet(
            packet, self.current_time, ack_received=ack_received
        )
        if result["status"] == "BLOCKED":
            self.priority_queue.add_packet(packet)
            return False

        self.simulation_events.append({
            "time": self.current_time,
            "event": "TRANSMISSION_ATTEMPT",
            "packet_id": packet.packet_id,
            "attempt": attempt_number,
        })

        # A completed data transmission means the destination receives the
        # bundle even if its return ACK is lost. Persist this independently so
        # a retry can be safely suppressed at the destination.
        first_delivery = self.packet_store.record_delivery(
            packet.packet_id, self.current_time + duration
        )
        self.simulation_events.append({
            "time": self.current_time + duration,
            "event": "DESTINATION_DELIVERED" if first_delivery else "DUPLICATE_SUPPRESSED",
            "packet_id": packet.packet_id,
        })

        event_time = result["ack_time"] if ack_received else result["timeout_time"]
        self.advance_time(event_time)

        if ack_received:
            self.transmission_manager.record_acknowledgement(packet)
            self.retry_not_before.pop(packet.packet_id, None)
            packet.retry_not_before = 0.0
            self.packet_store.save_packet(packet)
            self.simulation_events.append({
                "time": self.current_time,
                "event": "FINAL_ACK_RECEIVED",
                "packet_id": packet.packet_id,
            })
            return True

        packet.retransmit_count += 1
        self.packet_store.save_packet(packet)
        self.simulation_events.append({
            "time": self.current_time,
            "event": "ACK_TIMEOUT",
            "packet_id": packet.packet_id,
            "retransmit_count": packet.retransmit_count,
        })
        if packet.retransmit_count >= max(1, self.config.max_retransmissions):
            blackout = self.blackout_manager.is_blackout(
                self.current_time, self.link_context
            )
            packet.retransmit_count = 0
            self.simulation_events.append({
                "time": self.current_time,
                "event": "BLACKOUT_WAIT" if blackout else "RETRY_CYCLE_RESET",
                "packet_id": packet.packet_id,
            })

        if not packet.retention_expired:
            self.retry_not_before[packet.packet_id] = (
                self.current_time + self.config.ack_timeout_seconds
            )
            packet.retry_not_before = self.retry_not_before[packet.packet_id]
            self.packet_store.save_packet(packet)
            self.priority_queue.add_packet(packet)
        return True

    def run(self):
        self.load_and_select_packets()
        if not self.selected_packets:
            return self.get_results()

        first_arrival = min(packet.t_s for packet in self.selected_packets)
        saved_time = self.packet_store.get_simulation_time()
        self.current_time = max(first_arrival, saved_time or first_arrival)
        last_arrival = max(packet.t_s for packet in self.selected_packets)
        finite_contact_ends = [
            end for _, end in self.contact_manager.contact_windows
            if end != float("inf")
        ]
        finite_blackout_ends = [
            end for _, end in self.blackout_manager.scheduled_intervals
            if end != float("inf")
        ]
        retry_horizon = max(self.retry_not_before.values(), default=self.current_time)
        simulation_end = max(
            last_arrival + self.config.packet_ttl_seconds,
            self.current_time + self.config.packet_ttl_seconds,
            retry_horizon + self.config.packet_ttl_seconds,
            max(finite_contact_ends, default=last_arrival),
            max(finite_blackout_ends, default=last_arrival),
        )

        while self.current_time <= simulation_end:
            # New arrivals are admitted before each scheduling decision, so a
            # newly arrived CRITICAL packet precedes waiting lower priorities.
            self.admit_arriving_packets()
            packet = None
            if (self.contact_manager.is_contact_available(self.current_time)
                    and not self.blackout_manager.is_blackout(
                        self.current_time, self.link_context
                    )):
                packet = self._next_queued_packet()
            if packet is not None:
                if self._attempt_transmission(packet):
                    continue

            all_resolved = all(
                p.status == "ACKNOWLEDGED" or p.retention_expired
                for p in self.selected_packets
            )
            if all_resolved:
                break

            next_time = self._next_event_time(simulation_end)
            if next_time <= self.current_time:
                break
            self.advance_time(next_time)

        return self.get_results()

    def get_results(self):
        total = len(self.selected_packets)
        acknowledged = sum(p.status == "ACKNOWLEDGED" for p in self.selected_packets)
        expired = sum(p.retention_expired for p in self.selected_packets)
        return {
            "total_selected": total,
            "acknowledged": acknowledged,
            "failed": 0,
            "expired": expired,
            "still_queued": total - acknowledged,
            "transmission_attempts": len(self.transmission_manager.transmitted_packets),
            "simulation_end_time": self.current_time,
            "storage_used_bytes": self.packet_store.pending_bytes(),
            "storage_capacity_bytes": self.config.storage_capacity_bytes,
        }


def print_results(results):
    print("\n====================================")
    print(" BIOASTRA - DTN SIMULATION RESULTS")
    print("====================================")
    print(f"Selected packets:       {results['total_selected']}")
    print(f"Acknowledged packets:   {results['acknowledged']}")
    print(f"Expired packets:        {results['expired']}")
    print(f"Still queued:           {results['still_queued']}")
    print(f"Transmission attempts:  {results['transmission_attempts']}")
    print(f"Storage used:           {results['storage_used_bytes']} bytes")
    print(f"Simulation end time:    {results['simulation_end_time']:.2f} s")


if __name__ == "__main__":
    project_root = Path(__file__).resolve().parents[3]
    csv_path = project_root / "data" / "clean" / "packets_clean.csv"
    from app.services.dtn.network_config import NetworkConfig

    simulator = DTNSimulator(
        csv_path=csv_path,
        config=NetworkConfig(),
        contact_windows=[(0, float("inf"))],
    )
    print_results(simulator.run())
