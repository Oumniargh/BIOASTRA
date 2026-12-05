# BIOASTRA DTN simulator

## Packet lifecycle and priority

The simulator selects source records with status `QUEUED`. Packets are stored
when onboard capacity permits and scheduled by priority: CRITICAL, then
ADVISORY, then ROUTINE. A packet remains queued at the sender until its ACK is
received. A destination delivery is tracked separately so retransmission after
a lost ACK does not process the same bundle twice.

## Blackout enforcement

Every transmission attempt is subject to blackout enforcement, including the
first attempt and all retransmissions. A transmission is deferred if a blackout
is active at its start or if a scheduled blackout overlaps any part of its
transmission duration. Deferred packets remain queued and are retried when the
blackout has ended (or rechecked according to the external provider polling
interval).

Scheduled blackout intervals use simulation seconds. Optional NOAA R-scale
events are applied only when the configured link context identifies HF radio
on the sunlit side; a provider outage does not invent a blackout.

## Bundle lifetime (TTL)

The configured `packet_ttl_seconds` is a bundle lifetime measured from packet
creation time (`t_s`), not from storage admission or the beginning of a
transmission attempt. It continues to run while the bundle is waiting for
storage, queued, or awaiting a retry. A bundle that reaches its lifetime is
marked expired and is no longer eligible for transmission. Expired bundles are
not counted as still queued in simulation results.

CRITICAL bundles are exempt from automatic TTL expiration. ADVISORY and ROUTINE
bundles use the configured lifetime.

## Transmission and propagation timing

For a payload of `payload_bytes` at `data_rate_bps`, serialization duration
is:

`payload_bytes * 8 / data_rate_bps` seconds.

Destination arrival is recorded at:

`transmission_start + serialization_duration + latency_seconds`.

The destination sends its ACK after arrival. The sender receives the ACK at:

`transmission_start + serialization_duration + 2 * latency_seconds`.

Thus the one-way propagation delay affects destination arrival, while the
round-trip propagation delay affects ACK receipt. Queue waiting, contact
availability, and blackout deferrals add further delay before a packet can be
sent.

## Relevant configuration defaults

| Setting | Default |
| --- | ---: |
| Data rate | 64,000 bits/s (64 kbps) |
| One-way propagation latency | 2 seconds |
| ACK timeout | 30 seconds |
| Non-critical bundle lifetime | 86,400 seconds (24 hours) |
| Onboard storage capacity | 10,000,000 bytes |

## Regression coverage

The DTN simulator tests cover blackout deferral for initial and retry
transmissions, TTL expiration before storage admission and after creation,
critical-packet TTL exemption, and separate destination-arrival and ACK
propagation times.
