
from dataclasses import dataclass


VALID_PRIORITIES = {"CRITICAL", "ADVISORY", "ROUTINE"}

# Valeurs provenant du CSV
HISTORICAL_STATUSES = {"ACKNOWLEDGED", "QUEUED"}

# États possibles pendant la simulation
SIMULATION_STATUSES = {
    "QUEUED",
    "TRANSMITTING",
    "WAITING_ACK",
    "ACKNOWLEDGED",
    "EXPIRED",
    "FAILED",
}

TERMINAL_STATUSES = {"ACKNOWLEDGED", "EXPIRED", "FAILED"}


@dataclass
class Packet:
    packet_id: str
    crew_id: str
    priority: str
    payload_bytes: int
    historical_status: str
    created_ts: str
    t_s: float

    # Nombre de retransmissions déjà effectué dans les données historiques
    historical_retransmit_count: int = 0

    # Nombre de retransmissions pendant notre simulation
    retransmit_count: int = 0

    # Temps de vie restant du paquet, en secondes
    ttl_remaining: float | None = None

    # État courant du paquet
    status: str = ""

    def __post_init__(self):
        self.priority = self.priority.upper()
        self.historical_status = self.historical_status.upper()

        if self.historical_status not in HISTORICAL_STATUSES:
            raise ValueError(
                f"Invalid historical status: {self.historical_status}"
            )

        if self.priority not in VALID_PRIORITIES:
            raise ValueError(f"Invalid priority: {self.priority}")

        if not self.packet_id:
            raise ValueError("packet_id cannot be empty")

        if not self.crew_id:
            raise ValueError("crew_id cannot be empty")

        if self.payload_bytes <= 0:
            raise ValueError("payload_bytes must be positive")

        if self.historical_retransmit_count < 0:
            raise ValueError("historical_retransmit_count cannot be negative")

        if self.retransmit_count < 0:
            raise ValueError("retransmit_count cannot be negative")

        if self.t_s < 0:
            raise ValueError("t_s cannot be negative")

        if self.ttl_remaining is not None and self.ttl_remaining < 0:
            raise ValueError("ttl_remaining cannot be negative")

        if not self.status:
            self.status = self.historical_status
        else:
            self.status = self.status.upper()

        if self.status not in SIMULATION_STATUSES:
            raise ValueError(f"Invalid simulation status: {self.status}")

    def initialize_ttl(self, ttl_seconds):
        """Initialize the packet TTL when it enters the simulation."""
        if ttl_seconds <= 0:
            raise ValueError("TTL must be positive")

        self.ttl_remaining = float(ttl_seconds)

    def decrease_ttl(self, elapsed_seconds):
        """
        Decrease TTL as simulation time passes.
        Returns True if the packet expires.
        """
        if elapsed_seconds < 0:
            raise ValueError("Elapsed time cannot be negative")

        if self.ttl_remaining is None:
            raise ValueError("TTL has not been initialized")

        if self.status in TERMINAL_STATUSES:
            return False

        self.ttl_remaining = max(
            0.0,
            self.ttl_remaining - elapsed_seconds
        )

        if self.ttl_remaining == 0:
            self.status = "EXPIRED"
            return True

        return False

    def reset_for_replay(self):
        """
        Prepare the packet for a new simulation replay.
        Historical information is preserved.
        """
        self.status = "QUEUED"
        self.retransmit_count = 0
        self.ttl_remaining = None
