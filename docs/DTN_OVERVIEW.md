# BIOASTRA DTN: Architecture and Current Behavior

## 1. What DTN means

Delay-Tolerant Networking (DTN) is designed for links that are intermittent, delayed, or temporarily unavailable. Instead of requiring a continuous end-to-end connection, a node stores packets locally and forwards them when a usable communication opportunity becomes available.

The central pattern is **store, carry, and forward**:
1. A packet arrives and is stored.
2. It waits in a queue while no suitable contact is available.
3. The node forwards it when communication becomes possible.
4. The sender tracks the ACK independently from the data-link transmission.
5. The data link becomes available after the packet's data transmission ends, even while its ACK is still pending.
6. If no ACK arrives before the timeout, the packet remains queued and becomes eligible for retry at that timeout.
7. Once final delivery is acknowledged, the packet is marked acknowledged.

This lets communication continue despite gaps in connectivity.

## 2. What BIOASTRA currently does

BIOASTRA currently has a **single-hop, time-based DTN simulation**. It reads packet records from the cleaned CSV dataset, simulates their arrival times, schedules transmissions around contact windows and blackouts, and records whether packets receive a final ACK.

It is a simulator of packet-forwarding behavior; it is not currently a complete multi-node Bundle Protocol implementation.

### Packet input and selection

PacketLoader reads the cleaned packet CSV. Required columns are packet_id, crew_id, priority, payload_bytes, status, retransmit_count, created_ts, and t_s. The simulator selects records whose original status is QUEUED. Historical ACKNOWLEDGED records are not replayed as pending packets.

### Storage and packet statuses

The packet status vocabulary is deliberately limited to the two values in the cleaned dataset:
- **QUEUED:** pending delivery. It remains in this state while waiting for a contact, during retry handling, and while awaiting an ACK.
- **ACKNOWLEDGED:** final delivery has been confirmed by the simulator's ACK policy.

Temporary activity such as a transmission attempt or ACK timeout is recorded as simulation events and metadata; it does not create extra packet statuses.

Packet state is now persisted in a local SQLite database (by default, beside the input CSV as `<csv-name>.dtn.sqlite3`). Queued status, TTL/retention metadata, retransmission count, and retry-not-before time survive process restarts. Packets that cannot be admitted because the configured storage limit is full remain in the source backlog and are reconsidered as capacity becomes available. The SQLite path can be overridden with `storage_path`, or a store implementation can be injected with `packet_store`.

### Priority scheduling

PriorityQueue schedules packets in this order: **CRITICAL**, then **ADVISORY**, then **ROUTINE**. Packets with the same priority follow FIFO (first in, first out) order. Simultaneous arrivals are admitted in priority order. A newly arrived critical packet is considered before waiting advisory and routine packets at the next scheduling decision; an already-started packet transmission is not interrupted mid-packet.

### Retention / TTL

The configured packet TTL is used as the retention lifetime for non-critical packets:
- **CRITICAL:** no automatic TTL expiration.
- **ADVISORY** and **ROUTINE:** the configured TTL decreases while the packet remains queued.
- When a non-critical packet's retention lifetime reaches zero, it is counted as expired for simulation results, while its dataset status remains QUEUED.

A critical packet therefore remains pending through long contact gaps and blackouts. The configured storage-capacity limit is enforced when packets are admitted to the onboard queue. Capacity is reserved for known pending critical arrivals before lower-priority packets are admitted. When capacity is full, lower-priority arrivals are deferred rather than silently discarded; the simulator emits a `STORAGE_CAPACITY_BLOCKED` event and retries admission when capacity is released.

## 3. Contact-aware forwarding

ContactManager receives communication contact windows as intervals on the simulation clock, expressed in seconds. A contact is available from its start time up to, but not including, its end time.

Before attempting transmission, the simulator checks that the current time is inside a contact window and that the complete packet transmission can finish before that contact closes. Blackout checks are applied to retransmissions, not to the initial transmission.

If no suitable contact exists, the packet stays queued and the simulator advances to the next relevant event, such as a packet arrival, contact boundary, retry time, TTL expiry, or scheduled blackout boundary.

## 4. Blackout handling

BlackoutManager combines two independent sources of communication unavailability.

### A. Scheduled blackout intervals

The simulator can receive configured intervals through blackout_intervals. The BlackoutManager also exposes validated replace_scheduled_intervals and add_scheduled_interval methods so a mission-independent schedule can be refreshed between simulation runs. These intervals use the simulator's own time axis (seconds), not wall-clock timestamps. A scheduled blackout is checked whenever a packet is being resent after an ACK timeout. If the blackout is active, or begins before the resend can finish, that resend is deferred until the scheduled blackout interval ends. The initial transmission is not gated by this blackout check.

These intervals are useful for deterministic simulations and tests.

### B. Optional live NOAA solar radio-blackout information

NoaaSwpcProvider can read NOAA Space Weather Prediction Center's public observed scales JSON feed:

https://services.swpc.noaa.gov/products/noaa-scales.json

It reads the currently observed radio-blackout (R) scale. It does not interpret forecast probabilities as a current blackout and caches the response for the configured cache period.

NOAA's R-scale describes solar radio-blackout impacts on HF radio on Earth's sunlit side. BIOASTRA therefore only applies this external event when the caller supplies matching link context, for example:

    link_context = {
        'radio_band': 'HF',
        'sunlit_side': True,
    }

It must not automatically block UHF, optical, unspecified, or every network link. NOAA's live feed describes current real-world conditions; it must not be used as historical blackout data for an old simulation timeline.

NOAA integration is disabled by default. It can be enabled with NetworkConfig(enable_noaa_blackouts=True).

If the external provider cannot be reached, the current manager fails open: it records the provider error and does not invent a blackout. This avoids turning a NOAA service outage into a false communications outage. For safety-critical operational use, this policy should be reviewed; a deployment may instead pause transmission when external status is unknown.

## 5. Transmission, ACK, and retries

TransmissionManager calculates packet transmission duration as payload size in bits divided by data rate in bits per second. It also uses configured link latency and ACK timeout to calculate when an ACK or timeout event occurs.

The simulator schedules ACK and timeout events independently from data-link occupancy. Only one packet's data transmission can occupy the link at a time; once that transmission ends, another queued packet can start even if the earlier packet is still awaiting its ACK. ACK events are processed when due and can arrive while a later packet is transmitting. The packet remains QUEUED until its final ACK is processed.

The simulator's ack_policy is injectable for testing. If no policy is supplied, it currently defaults to successful ACKs. Tests or future simulation scenarios can provide a policy that returns no ACK for selected attempts.

When an ACK is received, the packet becomes ACKNOWLEDGED. When an ACK times out, the retransmission counter is incremented and the packet becomes eligible for another attempt. There is no maximum retransmission count: TTL controls eligibility. CRITICAL packets have no automatic TTL and can continue retrying until acknowledged; ADVISORY and ROUTINE packets stop being eligible when their TTL expires. The timeout itself makes the packet eligible for retry; the simulator does not wait for a second ACK-timeout interval.

Before each resend, the simulator rechecks blackout status. If a scheduled blackout blocks the resend, it waits until the end of the overlapping blackout interval. If an applicable live NOAA blackout is active and its end is unknown, the simulator schedules another check after the configured NOAA cache interval (or the simulation time step when the cache interval is zero).

Pending ACK/timeout events and the data-link busy-until time are persisted in SQLite. A restarted simulator restores these events so an in-flight packet is not retransmitted prematurely and a pending ACK can still complete.

The destination delivery registry is persisted separately from sender ACK state. When a packet arrives for the first time, the destination records and processes it once, then sends an ACK. If that ACK is lost, the sender retries. The destination recognizes the retry by packet ID, suppresses duplicate processing, and explicitly resends the ACK (DUPLICATE_ACK_RESENT). The ACK policy controls whether the ACK reaches the sender; it does not prevent the destination from sending the ACK. This is a simplified final-destination ACK model. It does not implement custody acknowledgments, hop-by-hop responsibility transfer, or multi-hop routing.

## 6. Main components

| Component | Responsibility |
|---|---|
| packet.py | Packet data, the two allowed statuses, priority validation, TTL/retention, and retry scheduling metadata. |
| packet_store.py | SQLite persistence for queued packet state, pending ACK/timeout scheduler state, and an idempotent destination-delivery registry. |
| packet_loader.py | Reads and validates cleaned CSV packet records. |
| priority_queue.py | Orders queued packets by priority and FIFO order. |
| network_config.py | Holds data rate, latency, TTL, ACK timeout, and optional NOAA settings. |
| contact_manager.py | Determines whether a scheduled communication contact is available and long enough. |
| transmission_manager.py | Calculates transmission and ACK/timeout timing. |
| blackout_manager.py | Combines configured blackout intervals with applicable external blackout events. |
| noaa_swpc_provider.py | Fetches and caches NOAA's current observed radio-blackout scale. |
| dtn_simulator.py | Coordinates packet arrivals, queueing, independent ACK/timeout events, link occupancy, contact and blackout checks, retries, TTL, and results. |

## 7. Current limitations and next engineering steps

1. **Single-hop only.** There is no next-hop selection, routing, or forwarding across multiple DTN nodes.
2. **Simplified ACK model.** ACK success is simulated through an injected policy; the default policy always succeeds. No real receiver or end-to-end network ACK is connected.
3. **Storage policy uses backpressure and critical reservation.** Known pending critical packets reserve capacity ahead of lower-priority arrivals. If critical traffic alone exceeds total capacity, excess packets remain in the source backlog until capacity becomes available.
4. **NOAA is not a universal link-outage source.** Its R-scale is relevant only to applicable HF links on Earth's sunlit side. It is not a source of planned contact schedules.
5. **Live data and historical replay are separate.** NOAA reports current conditions; reproducible historical simulations should use timestamped blackout data or configured simulation intervals.
6. **Tests need execution.** Regression tests cover critical arrivals during transmission and ACK waits, non-overlapping data transmissions, ACKs arriving during later transmissions, lost-ACK retries, duplicate suppression, blackout/contact boundaries, critical retention, and restart recovery of pending ACK/retry state. The test suite must be run before considering the changes verified.

## 8. Summary

BIOASTRA's DTN simulator models how queued packets wait for communication opportunities, are prioritized, avoid contact gaps and blackouts, are retransmitted after missing ACKs, and become acknowledged after simulated final delivery.

The design preserves the cleaned dataset's QUEUED and ACKNOWLEDGED statuses. Critical packets do not automatically expire. Scheduled outages can be simulated directly, while optional NOAA observations can represent relevant solar radio-blackout conditions.

The next major steps toward a more complete DTN system are connecting the simulated destination and ACK model to a real receiver, deciding whether critical traffic needs reserved storage, running the regression suite, and adding multi-hop routing if required by the project. The current code should be described as a single-hop DTN simulator, not a complete production DTN implementation.