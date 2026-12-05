from pathlib import Path

from app.services.dtn.packet_loader import PacketLoader
from app.services.dtn.priority_queue import PriorityQueue
from app.services.dtn.contact_manager import ContactManager
from app.services.dtn.transmission_manager import TransmissionManager


class DTNSimulator:
    """Single-hop store-and-forward simulator with final-destination ACKs.

    Packet status remains compatible with the cleaned dataset: QUEUED or
    ACKNOWLEDGED. Retry and retention details are simulation metadata.
    """

    def __init__(
        self, csv_path, config, contact_windows, time_step=1.0,
        ack_policy=None, blackout_checker=None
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

        # ack_policy(packet, attempt_number) can be injected for deterministic tests.
        self.ack_policy = ack_policy or (lambda packet, attempt_number: True)
        # Blackout integration is deliberately an interface, not a prediction model.
        self.blackout_checker = blackout_checker or (lambda current_time: False)

        self.current_time = 0.0
        self.all_packets = []
        self.selected_packets = []
        self.active_packets = {}
        self.retry_not_before = {}
        self.expired_packets = []
        self.simulation_events = []

    def load_and_select_packets(self):
        self.all_packets = self.packet_loader.load_packets()
        self.selected_packets = [
            packet for packet in self.all_packets
            if packet.historical_status == "QUEUED"
        ]
        self.selected_packets.sort(key=lambda packet: packet.t_s)
        return self.selected_packets

    def admit_arriving_packets(self):
        for packet in self.selected_packets:
            if packet.packet_id in self.active_packets or packet.t_s > self.current_time:
                continue
            packet.reset_for_replay()
            packet.initialize_ttl(self.config.packet_ttl_seconds)
            packet.decrease_ttl(max(0.0, self.current_time - packet.t_s))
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
                self.simulation_events.append({
                    "time": new_time,
                    "event": "RETENTION_EXPIRED",
                    "packet_id": packet.packet_id,
                })
        self.current_time = new_time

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

    def _next_contact_start(self):
        for start, end in self.contact_manager.contact_windows:
            if start > self.current_time:
                return start
        return None

    def _next_event_time(self, simulation_end):
        candidates = [min(simulation_end, self.current_time + self.time_step)]
        candidates.extend(
            packet.t_s for packet in self.selected_packets
            if packet.packet_id not in self.active_packets and packet.t_s > self.current_time
        )
        contact_start = self._next_contact_start()
        if contact_start is not None:
            candidates.append(contact_start)
        candidates.extend(
            retry_time for retry_time in self.retry_not_before.values()
            if retry_time > self.current_time
        )
        candidates.extend(
            self.current_time + packet.ttl_remaining
            for packet in self.active_packets.values()
            if packet.status == "QUEUED"
            and not packet.retention_expired
            and packet.ttl_remaining is not None
            and packet.ttl_remaining > 0
        )
        future = [value for value in candidates if value > self.current_time]
        return min(future) if future else simulation_end

    def _attempt_transmission(self, packet):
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
        event_time = result["ack_time"] if ack_received else result["timeout_time"]
        self.advance_time(event_time)

        if ack_received:
            self.transmission_manager.record_acknowledgement(packet)
            self.retry_not_before.pop(packet.packet_id, None)
            self.simulation_events.append({
                "time": self.current_time,
                "event": "FINAL_ACK_RECEIVED",
                "packet_id": packet.packet_id,
            })
            return True

        packet.retransmit_count += 1
        self.simulation_events.append({
            "time": self.current_time,
            "event": "ACK_TIMEOUT",
            "packet_id": packet.packet_id,
            "retransmit_count": packet.retransmit_count,
        })

        # A retry limit starts a new retry cycle; it never changes packet status.
        if packet.retransmit_count >= self.config.max_retransmissions:
            blackout = bool(self.blackout_checker(self.current_time))
            packet.retransmit_count = 0
            self.simulation_events.append({
                "time": self.current_time,
                "event": "BLACKOUT_DETECTED" if blackout else "RETRY_CYCLE_RESET",
                "packet_id": packet.packet_id,
            })

        if not packet.retention_expired:
            self.retry_not_before[packet.packet_id] = (
                self.current_time + self.config.ack_timeout_seconds
            )
            self.priority_queue.add_packet(packet)
        return True

    def run(self):
        self.load_and_select_packets()
        if not self.selected_packets:
            return self.get_results()

        self.current_time = min(packet.t_s for packet in self.selected_packets)
        last_arrival = max(packet.t_s for packet in self.selected_packets)
        finite_contact_ends = [
            end for _, end in self.contact_manager.contact_windows
            if end != float("inf")
        ]
        # A simulation horizon prevents an unreachable critical packet from
        # making the simulator run forever. The packet itself remains QUEUED.
        simulation_end = max(
            last_arrival + self.config.packet_ttl_seconds,
            max(finite_contact_ends, default=last_arrival),
        )

        while self.current_time <= simulation_end:
            self.admit_arriving_packets()

            pending = [
                packet for packet in self.active_packets.values()
                if packet.status == "QUEUED" and not packet.retention_expired
            ]
            if not pending and all(
                packet.packet_id in self.active_packets
                for packet in self.selected_packets
            ):
                break

            packet = self._next_queued_packet()
            if packet is not None and self.contact_manager.is_contact_available(self.current_time):
                if self._attempt_transmission(packet):
                    continue
                # A packet too large for the remaining contact waits for another window.

            next_time = self._next_event_time(simulation_end)
            if next_time <= self.current_time:
                break
            self.advance_time(next_time)

        return self.get_results()

    def get_results(self):
        total = len(self.selected_packets)
        acknowledged = sum(p.status == "ACKNOWLEDGED" for p in self.selected_packets)
        expired = sum(p.retention_expired for p in self.selected_packets)
        queued = total - acknowledged
        return {
            "total_selected": total,
            "acknowledged": acknowledged,
            "failed": 0,
            "expired": expired,
            "still_queued": queued,
            "transmission_attempts": len(self.transmission_manager.transmitted_packets),
            "simulation_end_time": self.current_time,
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
