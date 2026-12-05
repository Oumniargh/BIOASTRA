"""Run a terminal-only priority demo using only historically QUEUED packets.

The cleaned CSV is read-only. No ACKNOWLEDGED packet is reset or reused.
"""
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.dtn.packet_loader import PacketLoader
from app.services.dtn.priority_queue import PriorityQueue


def main():
    csv_path = PROJECT_ROOT / "data" / "clean" / "packets_clean.csv"
    packets = PacketLoader(csv_path).load_packets()

    queued_packets = [
        packet for packet in packets
        if packet.historical_status == "QUEUED"
    ]

    if not queued_packets:
        print("No QUEUED packets were found in the cleaned dataset.")
        return

    # Use actual queued records only; enqueue lower priorities first.
    selected = []
    for priority in ("ROUTINE", "ADVISORY", "CRITICAL"):
        selected.extend(
            packet for packet in queued_packets
            if packet.priority == priority
        )

    queue = PriorityQueue()
    print("BIOASTRA — priority demonstration (QUEUED records only)")
    print(f"Source: {csv_path.relative_to(PROJECT_ROOT)}")
    print(f"Total QUEUED packets in dataset: {len(queued_packets)}")

    print("\nEnqueue order (routine, advisory, critical):")
    for packet in selected:
        queue.add_packet(packet)
        print(
            f"  {packet.packet_id} | {packet.priority} | "
            f"{packet.crew_id} | status: {packet.historical_status}"
        )

    print("\nTransmission order selected by the priority queue:")
    position = 1
    while not queue.is_empty():
        packet = queue.get_next_packet()
        print(
            f"  {position}. {packet.packet_id} | {packet.priority} | "
            f"{packet.crew_id} | status: {packet.historical_status}"
        )
        position += 1

    print("\nOnly QUEUED source records were used. The CSV was not modified.")
    if not any(packet.priority == "CRITICAL" for packet in queued_packets):
        print("Note: No CRITICAL packet is QUEUED in this dataset, so a critical-over-routine test is not possible with these records.")


if __name__ == "__main__":
    main()
