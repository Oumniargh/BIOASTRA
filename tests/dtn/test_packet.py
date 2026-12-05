
from app.services.dtn.packet import Packet


packet = Packet(
    packet_id="PKT-100001",
    crew_id="AST-02",
    priority="CRITICAL",
    payload_bytes=710,
    historical_status="ACKNOWLEDGED",
    retransmit_count=0,
    created_ts="2026-11-10 00:05:00+00:00",
    t_s=300
)

print("Packet created successfully!")
print(packet)

print("\nHistorical status:", packet.historical_status)
print("Current status:", packet.status)

packet.reset_for_replay()

print("\nAfter replay reset:")
print("Historical status:", packet.historical_status)
print("Current status:", packet.status)
