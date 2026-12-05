# BIOASTRA
eclipsa hackathon challenge for astrotech club 


## DTN simulator

The DTN implementation and operational timing rules are documented in
[`docs/DTN.md`](docs/DTN.md). In brief, every transmission attempt is checked
against blackout intervals; non-critical bundle lifetime begins at packet
creation (critical bundles do not expire); and destination delivery is recorded
after one-way propagation latency. ACK arrival includes the return propagation
delay.
