
from app.services.dtn.packet_loader import PacketLoader


loader = PacketLoader("data/clean/packets_clean.csv")

packets = loader.load_packets()

print("Total packets:", len(packets))

print("\nFirst packet:")
print(packets[0])

print("\nLast packet:")
print(packets[-1])

print("\nStatus distribution:")

for status in ["ACKNOWLEDGED", "QUEUED"]:
    count = sum(
        1 for packet in packets
        if packet.historical_status == status
    )
    print(f"{status}: {count}")

print("\nPriority distribution:")

for priority in ["CRITICAL", "ADVISORY", "ROUTINE"]:
    count = sum(
        1 for packet in packets
        if packet.priority == priority
    )
    print(f"{priority}: {count}")
