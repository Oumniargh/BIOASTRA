
from app.services.dtn.packet import Packet
from app.services.dtn.network_config import NetworkConfig
from app.services.dtn.contact_manager import ContactManager
from app.services.dtn.transmission_manager import TransmissionManager


def create_packet():

    return Packet(
        packet_id="PKT-TEST-001",
        crew_id="AST-01",
        priority="CRITICAL",
        payload_bytes=2000,
        historical_status="QUEUED",
        retransmit_count=0,
        created_ts="2026-11-10 00:00:00+00:00",
        t_s=0
    )


def test_transmission_manager():

    config = NetworkConfig()

    contact_manager = ContactManager([
        (0, 1000)
    ])

    manager = TransmissionManager(
        config,
        contact_manager
    )

    packet = create_packet()

    print("BIOASTRA - Transmission Manager Test")
    print("-------------------------------------")

    # Test 1: Successful transmission
    result = manager.transmit_packet(
        packet,
        current_time=10,
        weather_status="NORMAL",
        ack_received=True
    )

    print("\nTest 1 - Successful transmission")
    print(result)

    assert result["status"] == "ACKNOWLEDGED"
    assert packet.status == "ACKNOWLEDGED"

    # Test 2: Communication blocked by weather
    packet2 = create_packet()
    packet2.packet_id = "PKT-TEST-002"

    result = manager.transmit_packet(
        packet2,
        current_time=20,
        weather_status="ANOMALOUS"
    )

    print("\nTest 2 - Weather interruption")
    print(result)

    assert result["status"] == "BLOCKED"
    assert packet2.status == "QUEUED"

    print("\nAll transmission tests passed!")


if __name__ == "__main__":
    test_transmission_manager()
