import pandas as pd

from app.services.dtn.dtn_simulator import DTNSimulator
from app.services.dtn.network_config import NetworkConfig


def write_packets(path, rows):
    pd.DataFrame(rows).to_csv(path, index=False)


def packet(packet_id, priority, t_s=0):
    return {
        "packet_id": packet_id,
        "crew_id": "CREW-1",
        "priority": priority,
        "payload_bytes": 100,
        "status": "QUEUED",
        "retransmit_count": 0,
        "created_ts": "2026-12-05T00:00:00Z",
        "t_s": t_s,
    }


def test_critical_packet_does_not_expire_without_contact(tmp_path):
    csv_path = tmp_path / "packets.csv"
    write_packets(csv_path, [packet("critical-1", "CRITICAL")])
    simulator = DTNSimulator(
        csv_path, NetworkConfig(packet_ttl_seconds=10),
        contact_windows=[],
    )

    result = simulator.run()
    critical = simulator.selected_packets[0]

    assert result["still_queued"] == 1
    assert result["expired"] == 0
    assert critical.status == "QUEUED"
    assert critical.ttl_remaining is None
    assert critical.retention_expired is False


def test_noncritical_packet_expires_while_waiting_for_contact(tmp_path):
    csv_path = tmp_path / "packets.csv"
    write_packets(csv_path, [packet("routine-1", "ROUTINE")])
    simulator = DTNSimulator(
        csv_path, NetworkConfig(packet_ttl_seconds=10),
        contact_windows=[],
    )

    result = simulator.run()
    routine = simulator.selected_packets[0]

    assert result["expired"] == 1
    assert result["still_queued"] == 1
    assert routine.status == "QUEUED"
    assert routine.retention_expired is True


def test_priority_queue_sends_critical_before_routine(tmp_path):
    csv_path = tmp_path / "packets.csv"
    write_packets(csv_path, [
        packet("routine-1", "ROUTINE"),
        packet("critical-1", "CRITICAL"),
    ])
    simulator = DTNSimulator(
        csv_path, NetworkConfig(),
        contact_windows=[(0, float("inf"))],
    )

    result = simulator.run()

    attempts = [
        event["packet_id"] for event in simulator.simulation_events
        if event["event"] == "TRANSMISSION_ATTEMPT"
    ]
    assert attempts == ["critical-1", "routine-1"]
    assert result["acknowledged"] == 2
    assert {p.status for p in simulator.selected_packets} == {"ACKNOWLEDGED"}


def test_packet_is_retried_after_missing_ack_without_new_status(tmp_path):
    csv_path = tmp_path / "packets.csv"
    write_packets(csv_path, [packet("retry-1", "CRITICAL")])
    policy_calls = []

    def ack_policy(packet_obj, attempt_number):
        policy_calls.append(attempt_number)
        return attempt_number >= 2

    simulator = DTNSimulator(
        csv_path,
        NetworkConfig(ack_timeout_seconds=1),
        contact_windows=[(0, float("inf"))],
        ack_policy=ack_policy,
    )

    result = simulator.run()
    packet_obj = simulator.selected_packets[0]

    assert policy_calls == [1, 2]
    assert result["transmission_attempts"] == 2
    assert packet_obj.status == "ACKNOWLEDGED"

import pandas as pd

from app.services.dtn.dtn_simulator import DTNSimulator
from app.services.dtn.network_config import NetworkConfig


def test_packet_waits_queued_until_scheduled_blackout_ends(tmp_path):
    csv_path = tmp_path / "packets.csv"
    pd.DataFrame([{
        "packet_id": "blackout-1",
        "crew_id": "CREW-1",
        "priority": "CRITICAL",
        "payload_bytes": 100,
        "status": "QUEUED",
        "retransmit_count": 0,
        "created_ts": "2026-12-05T00:00:00Z",
        "t_s": 0,
    }]).to_csv(csv_path, index=False)

    simulator = DTNSimulator(
        csv_path,
        NetworkConfig(),
        contact_windows=[(0, 100)],
        blackout_intervals=[(0, 20)],
    )
    result = simulator.run()

    attempts = [
        event for event in simulator.simulation_events
        if event["event"] == "TRANSMISSION_ATTEMPT"
    ]
    assert result["acknowledged"] == 1
    assert len(attempts) == 1
    assert attempts[0]["time"] >= 20

def test_transmission_does_not_overlap_a_scheduled_blackout(tmp_path):
    csv_path = tmp_path / "packets.csv"
    pd.DataFrame([packet("overlap-1", "CRITICAL")]).to_csv(csv_path, index=False)
    simulator = DTNSimulator(
        csv_path,
        NetworkConfig(),
        contact_windows=[(0, 100)],
        blackout_intervals=[(0.005, 20)],
    )

    result = simulator.run()
    attempts = [
        event for event in simulator.simulation_events
        if event["event"] == "TRANSMISSION_ATTEMPT"
    ]
    assert result["acknowledged"] == 1
    assert len(attempts) == 1
    assert attempts[0]["time"] >= 20
