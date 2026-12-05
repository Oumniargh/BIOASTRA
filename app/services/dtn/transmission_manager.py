
class TransmissionManager:
    """
    Simulates sequential packet transmission between
    the spacecraft and the ground station.
    """

    def __init__(self, config, contact_manager):

        self.config = config
        self.contact_manager = contact_manager

        self.transmitted_packets = []
        self.acknowledged_packets = []
        self.failed_packets = []

    def transmit_packet(
        self,
        packet,
        current_time,
        weather_status="NORMAL",
        ack_received=True
    ):
        """
        Simulate one packet transmission and ACK reception.
        """

        # 1. Check communication availability
        if not self.contact_manager.can_communicate(
            current_time,
            weather_status
        ):
            return {
                "status": "BLOCKED",
                "packet_id": packet.packet_id
            }

        # 2. Calculate transmission duration
        transmission_time = (
            packet.payload_bytes * 8
        ) / self.config.data_rate_bps

        # 3. Check whether the packet TTL is handled
        # by the simulator before transmission.

        # 4. Simulate transmission and ACK
        self.transmitted_packets.append(packet.packet_id)

        if ack_received:

            packet.status = "ACKNOWLEDGED"

            self.acknowledged_packets.append(packet.packet_id)

            return {
                "status": "ACKNOWLEDGED",
                "packet_id": packet.packet_id,
                "transmission_time": transmission_time,
                "ack_time": (
                    current_time
                    + transmission_time
                    + self.config.latency_seconds
                )
            }

        # 5. No ACK received
        packet.retransmit_count += 1

        if packet.retransmit_count > self.config.max_retransmissions:

            packet.status = "FAILED"
            self.failed_packets.append(packet.packet_id)

            return {
                "status": "FAILED",
                "packet_id": packet.packet_id
            }

        return {
            "status": "WAITING_ACK",
            "packet_id": packet.packet_id,
            "retransmit_count": packet.retransmit_count
        }
