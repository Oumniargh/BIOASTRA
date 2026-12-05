
from dataclasses import dataclass


@dataclass
class NetworkConfig:
    """
    Basic configuration of the BIOASTRA DTN network.
    """

    # Transmission speed (bits per second)
    data_rate_bps: int = 64_000

    # Communication propagation delay (seconds)
    latency_seconds: float = 2.0

    
    # Common TTL for all packets (seconds)
    packet_ttl_seconds: float = 86_400


    # Maximum waiting time for an ACK (seconds)
    ack_timeout_seconds: float = 30.0

    # Onboard packet storage capacity (bytes)
    storage_capacity_bytes: int = 10_000_000

    # Maximum retransmission attempts
    max_retransmissions: int = 3

    def __post_init__(self):

        if self.packet_ttl_seconds <= 0:
            raise ValueError("Packet TTL must be positive")
        if self.data_rate_bps <= 0:
            raise ValueError("Data rate must be positive")

        if self.latency_seconds < 0:
            raise ValueError("Latency cannot be negative")

        if self.ack_timeout_seconds <= 0:
            raise ValueError("ACK timeout must be positive")

        if self.storage_capacity_bytes <= 0:
            raise ValueError("Storage capacity must be positive")

        if self.max_retransmissions < 0:
            raise ValueError("Max retransmissions cannot be negative")
