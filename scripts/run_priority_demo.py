"""Run a terminal-only priority demo using packets from the cleaned dataset.

The CSV is read-only. Historical ACKNOWLEDGED records are reset in memory
for this isolated replay so the demo can include existing CRITICAL packets.
"""
from pathlib import Path

from app.services.dtn.packet_loader import PacketLoader
from app.services.dtn.priority_queue import PriorityQueue


def main():
    project_root = Path(__file__).resolve().parents[1]
    csv_path = project_root / "data" / "clean" / "packets_clean.csv"

    packets = PacketLoader(csv_path).load_packets()

    # Pick existing records, deliberately enqueue lower priorities first.
    # This makes it visible that priority outranks arrival order.
    sample = []
    for priority, count in (("ROUTINE", 3), ("ADVISORY", 1), ("CRITICAL", 1)):
        matches = [packet for packet in packets if packet.priority == priority]
        if len(matches) < count:
            raise RuntimeError(f"Not enough {priority} packets in {csv_path}")
        sample.extend(matches[:count])

    queue = PriorityQueue()
    print("BIOASTRA — packet priority demonstration")
    print(f"Source: {csv_path.relative_to(project_root)}")
    print("\nEnqueue order (existing records from the CSV):")
    for packet in sample:
        original_status = packet.historical_status
        packet.reset_for_replay()  # in-memory only; does not edit the CSV
        queue.add_packet(packet)
        print(
            f"  {packet.packet_id} | {packet.priority} | "
            f"{packet.crew_id} | source status: {original_status}"
        )

    print("\nTransmission order selected by the priority queue:")
    position = 1
    while not queue.is_empty():
        packet = queue.get_next_packet()
        print(f"  {position}. {packet.packet_id} | {packet.priority} | {packet.crew_id}")
        position += 1

    print("\nExpected priority: CRITICAL, then ADVISORY, then ROUTINE (FIFO within each level).")
    print("Demo complete. The source CSV was not modified.")


if __name__ == "__main__":
    main()
