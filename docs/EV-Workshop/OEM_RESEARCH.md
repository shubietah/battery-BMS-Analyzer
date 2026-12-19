# OEM protocol research — 2026-12-19
Targets: Tactrix Openport 2.0 and VXDIAG VCX SE. THINKDIAG deferred.
## Sources
- https://www.tactrix.com/index.php/index.php?Itemid=41&catid=41%3Aj2534&id=65%3Awhere-can-i-find-j2534-documentation&option=com_content&view=article — vendor API examples and SAE standard access; full standard not obtained.
- https://docs.openvehicles.com/en/latest/ — community vehicle research, not OEM approval.
- https://github.com/openvehicles/Open-Vehicle-Monitoring-System-3 — source research; pin revisions and review license before reuse.
- https://docs.openvehicles.com/en/latest/components/vehicle_nissanleaf/docs/ — Leaf network mapping; ZE0 and ZE1 access differs.
- https://www.oemrepairinfo.ca/ — directory for official manufacturer service information; subscriptions and regional applicability pending.
## Priority queue
BYD, Geely, Zeekr, MG, Changan, GAC, Chery, Hyundai, Kia, Volkswagen, Nissan, Tesla, Toyota/Lexus, Honda, Mitsubishi, Ford; then BMW, Mercedes-Benz, GM and other catalog models.
Initial community leads: BYD Atto 3, MG EV, Hyundai Ioniq/Kona/Ioniq 5, Kia Niro/Soul/EV6, Nissan Leaf/e-NV200, VW e-Golf/e-Up, BMW i3, Tesla Model S/3, GM Bolt/Volt, Toyota bZ4X, Mitsubishi i-MiEV. All research-only.
## Required evidence per operation
Exact market/year/trim, pack and ECU part/firmware, transport and bus access, address format, request and response, signal offset/length/endianness/scaling/sign/sentinel, topology, DTC status, source revision/page, license, redacted fixture, expected result and validation date.
Do not enable vehicle requests from catalog entries. Unknown values remain unknown. No security bypass, programming, or service writes.
VXDIAG vendor API version, bitness and licensed vehicle coverage not yet verified. No physical testing.
