
from pathlib import Path

from app.services.dtn.packet_loader import PacketLoader
from app.services.dtn.priority_queue import PriorityQueue
from app.services.dtn.contact_manager import ContactManager
from app.services.dtn.transmission_manager import TransmissionManager
from app.services.dtn.network_config import NetworkConfig


class DTNSimulator:

    def __init__(
        self,
        csv_path,
        config,
        contact_windows,
        time_step=1.0
    ):
        self.csv_path = Path(csv_path)
        self.config = config
        self.time_step = time_step

        if self.time_step <= 0:
            raise ValueError("time_step must be positive")

        # Components
        self.packet_loader = PacketLoader(self.csv_path)
        self.priority_queue = PriorityQueue()

        self.contact_manager = ContactManager(contact_windows)

        self.transmission_manager = TransmissionManager(
            config,
            self.contact_manager
        )

        # Simulation state
        self.current_time = 0.0
        self.weather_status = "NORMAL"

        self.all_packets = []
        self.selected_packets = []

        # Packets currently waiting in the priority queue
        self.active_queued = {}

        self.expired_packets = []
        self.simulation_events = []

    def load_and_select_packets(self):
        """Load the dataset and select only QUEUED packets."""

        self.all_packets = self.packet_loader.load_packets()

        self.selected_packets = [
            packet
            for packet in self.all_packets
            if packet.historical_status == "QUEUED"
        ]

        self.selected_packets.sort(
            key=lambda packet: packet.t_s
        )

        return self.selected_packets

    def admit_arriving_packets(self):
        """Admit packets when their creation time is reached."""

        for packet in self.selected_packets:

            if packet.status != "QUEUED":
                continue

            if packet.packet_id in self.active_queued:
                continue

            if packet.t_s > self.current_time:
                continue

            # Initialize the packet for this simulation
            packet.reset_for_replay()

            packet.initialize_ttl(
                self.config.packet_ttl_seconds
            )

            # Account for the time since packet creation
            packet_age = self.current_time - packet.t_s

            if packet_age > 0:
                packet.decrease_ttl(packet_age)

            if packet.status == "EXPIRED":
                self.expired_packets.append(packet)
                continue

            self.priority_queue.add_packet(packet)

            self.active_queued[packet.packet_id] = packet

            self.simulation_events.append({
                "time": self.current_time,
                "event": "PACKET_ARRIVED",
                "packet_id": packet.packet_id
            })

    def advance_time(self, new_time):
        """Advance time and decrease TTL for queued packets."""

        elapsed = new_time - self.current_time

        if elapsed <= 0:
            return

        for packet in list(self.active_queued.values()):

            expired = packet.decrease_ttl(elapsed)

            if expired:
                self.expired_packets.append(packet)

                self.active_queued.pop(
                    packet.packet_id,
                    None
                )

                self.simulation_events.append({
                    "time": new_time,
                    "event": "PACKET_EXPIRED",
                    "packet_id": packet.packet_id
                })

        self.current_time = new_time

    def get_next_valid_packet(self):
        """Retrieve the highest-priority valid packet."""

        while not self.priority_queue.is_empty():

            packet = self.priority_queue.get_next_packet()

            if packet.status != "QUEUED":
                continue

            self.active_queued.pop(
                packet.packet_id,
                None
            )

            return packet

        return None

    def transmit_next_packet(self):
        """Transmit the next packet if communication is possible."""

        packet = self.get_next_valid_packet()

        if packet is None:
            return False

        result = self.transmission_manager.transmit_packet(
            packet=packet,
            current_time=self.current_time,
            weather_status=self.weather_status,
            ack_received=True
        )

        self.simulation_events.append({
            "time": self.current_time,
            "event": result["status"],
            "packet_id": packet.packet_id
        })

        if result["status"] == "BLOCKED":

            self.priority_queue.add_packet(packet)

            self.active_queued[packet.packet_id] = packet

            return False

        if result["status"] == "ACKNOWLEDGED":

            # Current TransmissionManager assumes ACK success.
            self.advance_time(result["ack_time"])

        return True

    def all_packets_finished(self):
        """Check whether every selected packet has a terminal status."""

        terminal_statuses = {
            "ACKNOWLEDGED",
            "FAILED",
            "EXPIRED"
        }

        return all(
            packet.status in terminal_statuses
            for packet in self.selected_packets
        )

    def run(self, weather_status="NORMAL"):
        """Execute the DTN simulation."""

        self.weather_status = weather_status.upper()

        if self.weather_status not in {
            "NORMAL",
            "ANOMALOUS"
        }:
            raise ValueError("Invalid weather status")

        self.load_and_select_packets()

        if not self.selected_packets:
            print("No QUEUED packets found in the dataset.")
            return self.get_results()

        # Start at the first selected packet arrival
        self.current_time = min(
            packet.t_s
            for packet in self.selected_packets
        )

        last_arrival = max(
            packet.t_s
            for packet in self.selected_packets
        )

        # Simulation safety limit
        simulation_end = (
            last_arrival + self.config.packet_ttl_seconds
        )

        while self.current_time <= simulation_end:

            # 1. Admit packets that have arrived
            self.admit_arriving_packets()

            # 2. Stop when every selected packet is finished
            if self.all_packets_finished():
                break

            # 3. Check communication availability
            if not self.priority_queue.is_empty():

                can_communicate = (
                    self.contact_manager.can_communicate(
                        self.current_time,
                        self.weather_status
                    )
                )

                # 4. Transmit if communication is available
                if can_communicate:

                    transmitted = self.transmit_next_packet()

                    if transmitted:
                        continue

            # 5. Find the next packet arrival
            future_arrivals = [
                packet.t_s
                for packet in self.selected_packets
                if (
                    packet.status == "QUEUED"
                    and packet.packet_id not in self.active_queued
                    and packet.t_s > self.current_time
                )
            ]

            # 6. Calculate the next simulation time
            next_time = min(
                self.current_time + self.time_step,
                simulation_end
            )

            if future_arrivals:
                next_time = min(
                    next_time,
                    min(future_arrivals)
                )

            if next_time <= self.current_time:
                break

            # 7. Advance time and update TTL
            self.advance_time(next_time)

        return self.get_results()

    def get_results(self):
        """Calculate final simulation statistics."""

        total = len(self.selected_packets)

        acknowledged = sum(
            packet.status == "ACKNOWLEDGED"
            for packet in self.selected_packets
        )

        failed = sum(
            packet.status == "FAILED"
            for packet in self.selected_packets
        )

        expired = sum(
            packet.status == "EXPIRED"
            for packet in self.selected_packets
        )

        queued = sum(
            packet.status == "QUEUED"
            for packet in self.selected_packets
        )

        return {
            "total_selected": total,
            "acknowledged": acknowledged,
            "failed": failed,
            "expired": expired,
            "still_queued": queued,
            "transmission_attempts": len(
                self.transmission_manager.transmitted_packets
            ),
            "simulation_end_time": self.current_time
        }


def print_results(results):

    print("\n====================================")
    print(" BIOASTRA - DTN SIMULATION RESULTS")
    print("====================================")

    print(f"Selected packets:       {results['total_selected']}")
    print(f"Acknowledged packets:   {results['acknowledged']}")
    print(f"Failed packets:         {results['failed']}")
    print(f"Expired packets:        {results['expired']}")
    print(f"Still queued:           {results['still_queued']}")
    print(f"Transmission attempts:  {results['transmission_attempts']}")
    print(f"Simulation end time:    {results['simulation_end_time']:.2f} s")


if __name__ == "__main__":

    project_root = Path(__file__).resolve().parents[3]

    csv_path = (
        project_root
        / "data"
        / "clean"
        / "packets_clean.csv"
    )

    config = NetworkConfig()

    # First scenario: continuous contact and normal weather
    contact_windows = [
        (0, float("inf"))
    ]

    simulator = DTNSimulator(
        csv_path=csv_path,
        config=config,
        contact_windows=contact_windows,
        time_step=1.0
    )

    results = simulator.run(
        weather_status="NORMAL"
    )

    print_results(results)
