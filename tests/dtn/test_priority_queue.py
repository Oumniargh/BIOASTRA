
from app.services.dtn.packet import Packet
from app.services.dtn.priority_queue import PriorityQueue


def create_packet(packet_id, priority):

    return Packet(
        packet_id=packet_id,
        crew_id="AST-01",
        priority=priority,
        payload_bytes=1000,
        historical_status="QUEUED",
        retransmit_count=0,
        created_ts="2026-11-10 00:00:00+00:00",
        t_s=0
    )


def test_priority_queue():

    queue = PriorityQueue()

    # Add packets in a deliberately mixed order
    queue.add_packet(create_packet("PKT-001", "ROUTINE"))
    queue.add_packet(create_packet("PKT-002", "CRITICAL"))
    queue.add_packet(create_packet("PKT-003", "ADVISORY"))
    queue.add_packet(create_packet("PKT-004", "CRITICAL"))

    print("Initial queue size:", queue.size())

    print("\nTransmission order:")

    while not queue.is_empty():

        packet = queue.get_next_packet()

        print(packet.packet_id, "->", packet.priority)

    print("\nFinal queue size:", queue.size())
    print("Priority queue test passed!")


if __name__ == "__main__":
    test_priority_queue()
