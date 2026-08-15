# SOC Demo Lab — Scenario-Driven Virtual SOC on Proxmox

A compact, single-node Proxmox virtual lab demonstrating a full SOC detection-and-response pipeline for a client proposal: **SOCMINT Collection → Threat Intelligence Enrichment → Offensive Security Simulation → Network IP Logging → SIEM Correlation & Alerting → EDR Detection**.

Built as a proof-of-concept for a client demo — optimized for a single rehearsed attack scenario, not production scale or hardening.

## Architecture

```
                    ┌─────────────────────────────────────────────┐
                    │          INTELLIGENCE LAYER                  │
                    │                                              │
  [Telegram Channels] ──(MTProto/Telethon)──> [SOCMINT Collector] │
                    │         │ (Regex IP Extraction)              │
                    │         │ (PyCTI STIX 2.1 Push)              │
                    │         ▼                                    │
                    │   [OpenCTI Platform] <── AlienVault OTX      │
                    │     (Threat Actor Profiles, STIX Graphs)     │
                    │         │                                    │
                    │         │ (Live Stream to Splunk)             │
                    └─────────┼────────────────────────────────────┘
                              │
                    ┌─────────┼────────────────────────────────────┐
                    │         ▼      DETECTION LAYER               │
                    │                                              │
  [Kali / ART]  ──attack──>  [Windows Victim: Sysmon + S1 EDR]    │
       │                            │                              │
       └────────────┬───────────────┘                              │
                    │ (traffic on isolated bridge, flood-mode)     │
              [Suricata NDR/Gateway]                               │
                    │                                              │
                    │ (Universal Forwarder)                        │
                    ▼                                              │
              [Splunk Enterprise + SSE]                            │
                    │                                              │
                    ├── Correlation: dest_ip vs threat-intel IPs   │
                    ├── Alert: "Malicious IP Connection Detected"  │
                    └── Dashboard: unified SOC view                │
                    └──────────────────────────────────────────────┘
```

## What this demonstrates

| Capability | How |
|---|---|
| **SOCMINT / Telegram Monitoring** | Custom Python collector monitors Telegram channels via MTProto, extracts IPv4 indicators with regex, pushes STIX 2.1 observables to OpenCTI with confidence scoring and `SOCMINT`/`Telegram` tags |
| **Threat Intelligence** | OpenCTI ingests from multiple sources (live OTX feeds, Telegram SOCMINT, analyst-curated indicators), maintains threat actor profiles with STIX relationship graphs |
| **Offensive Security** | Kali (Nmap/Hydra/Metasploit) for recon/access + Atomic Red Team for MITRE ATT&CK-mapped post-compromise techniques |
| **IP Logging / NDR** | Suricata captures full 5-tuple connection metadata for every flow, independent of alert/signature matching |
| **SIEM Correlation & Alerting** | Splunk ingests Suricata logs, correlates destination IPs against threat-intel-sourced indicators (from OpenCTI/Telegram/OTX), fires alerts with enriched context |
| **EDR** | SentinelOne detects and alerts on host-based attack techniques (credential dumping, suspicious PowerShell, etc.) |

## The Demo Story (10-minute attack lifecycle)

```
[Telegram SOCMINT]     [Kali Offensive Tools]
   Analyst finds            Launch simulated
   suspicious IP ──push──>  attack using that
   in channel               exact IP
        │                       │
        ▼                       ▼
   [OpenCTI]              [Suricata NDR]
   Tags IP as C2,          Captures connection,
   links to threat ──>     logs full metadata
   actor profile               │
        │                       ▼
        └──────────────>  [Splunk SIEM]
                          Correlates flow against
                          OpenCTI indicators,
                          fires alert with full
                          threat context
                               │
                               ▼
                          [SentinelOne EDR]
                          Independently detects
                          host-based technique
```

## Repo structure

```
soc-demo-lab/
├── README.md
├── docs/
│   ├── architecture.md              — network diagram, VM specs, IP scheme
│   ├── build-runbook.md             — full step-by-step build instructions
│   └── troubleshooting-log.md       — real issues hit and how they were solved
├── collectors/
│   └── telegram-socmint/
│       ├── telegram_socmint_collector.py  — the SOCMINT collector script
│       ├── requirements.txt               — Python dependencies
│       └── config/
│           └── config.example.json        — sanitized config template
├── configs/
│   ├── suricata/                    — suricata.yaml excerpt (sanitized)
│   ├── splunk/                      — correlation search SPL, lookup CSV template, dashboard XML
│   ├── opencti/                     — docker-compose .env example, OTX connector example
│   └── proxmox/                     — hookscript for bridge flood-fix persistence
└── scripts/
    └── bridge-flood-fix.sh          — fixes Linux bridge switching for NDR visibility
```

## Notable technical findings

### 1. Proxmox Linux bridge + NDR visibility
A Linux bridge in Proxmox behaves like a real switch (MAC learning), which means a passive NDR sensor VM will **not** see unicast traffic between two other VMs by default. Fix: disable MAC learning and force flooding on relevant tap interfaces. Details in [`docs/troubleshooting-log.md`](docs/troubleshooting-log.md).

### 2. Telegram as a SOCMINT source for automated threat intel
Telegram channels are a significant, undermonitored source of threat intelligence — adversary infrastructure, leaked credentials, C2 IPs, and malware hashes are regularly shared in specific communities. The collector in this project demonstrates that ingesting from this source into a structured threat intel platform (OpenCTI) can be fully automated with ~100 lines of Python, requiring no commercial SOCMINT tooling.

## Known limitations

- **SentinelOne → Splunk integration was not completed** — S1's own console was used directly for EDR demonstration. See [`docs/troubleshooting-log.md`](docs/troubleshooting-log.md) item #9 for the full debugging path and pointers for anyone picking this up.
- Built for a controlled, isolated lab as a client demo POC. Not hardened for production use.
- All example configs have credentials/tokens/IPs redacted — replace with your own before use.

## License

MIT License. Free for educational, research, and non-commercial security engineering usage.
