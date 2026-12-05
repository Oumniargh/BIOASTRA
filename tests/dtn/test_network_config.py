
from app.services.dtn.network_config import NetworkConfig


def test_default_config():

    config = NetworkConfig()

    print("BIOASTRA DTN - Network Configuration")
    print("------------------------------------")

    print("Data rate:", config.data_rate_bps, "bps")
    print("Latency:", config.latency_seconds, "seconds")
    print("ACK timeout:", config.ack_timeout_seconds, "seconds")
    print("Storage:", config.storage_capacity_bytes, "bytes")
    print("Max retransmissions:", config.max_retransmissions)

    print("\nConfiguration test passed!")


if __name__ == "__main__":
    test_default_config()
