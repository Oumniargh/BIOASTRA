
import pandas as pd

from app.services.dtn.packet import Packet


class PacketLoader:

    def __init__(self, csv_path):
        self.csv_path = csv_path

    def load_packets(self):
        df = pd.read_csv(self.csv_path)

        required_columns = [
            "packet_id",
            "crew_id",
            "priority",
            "payload_bytes",
            "status",
            "retransmit_count",
            "created_ts",
            "t_s"
        ]

        missing_columns = [
            col for col in required_columns
            if col not in df.columns
        ]

        if missing_columns:
            raise ValueError(
                f"Missing CSV columns: {missing_columns}"
            )

        if df[required_columns].isnull().any().any():
            raise ValueError("CSV contains missing required values")

        if df["packet_id"].duplicated().any():
            raise ValueError("Duplicate packet IDs detected")

        packets = []

        for _, row in df.iterrows():

            packet = Packet(
                packet_id=str(row["packet_id"]),
                crew_id=str(row["crew_id"]),
                priority=str(row["priority"]),
                payload_bytes=int(row["payload_bytes"]),
                historical_status=str(row["status"]),
                historical_retransmit_count=int(row["retransmit_count"]),
                created_ts=str(row["created_ts"]),
                t_s=float(row["t_s"])
            )

            packets.append(packet)

        return packets
