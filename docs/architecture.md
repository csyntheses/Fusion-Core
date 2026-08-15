# Architecture

## Full pipeline diagram

```
═══════════════════════════════════════════════════════════════════
                    INTELLIGENCE LAYER
═══════════════════════════════════════════════════════════════════

  ┌──────────────────┐       ┌────────────────────┐
  │ Telegram Channels│       │ AlienVault OTX     │
  │ (threat intel,   │       │ (passive threat     │
  │  C2 IPs, IOCs)   │       │  feed ingestion)   │
  └────────┬─────────┘       └────────┬───────────┘
           │ MTProto/Telethon          │ Docker connector
           ▼                           ▼
  ┌──────────────────┐     ┌────────────────────┐
  │ SOCMINT Collector│     │ OpenCTI Platform    │
  │ (Python script)  │────>│ (Docker, VM 703)   │
  │ - Regex IP parse │     │ - Threat actors    │
  │ - STIX 2.1 push  │     │ - STIX graphs      │
  │ - Confidence 85  │     │ - Indicator mgmt   │
  │ - Auto-tagging   │     │ - Live Stream API  │
  └──────────────────┘     └────────┬───────────┘
                                    │ Live Stream
                                    │ (TA-opencti-for-splunk)
═══════════════════════════════════════╤═══════════════════════════
                    DETECTION LAYER    │
═══════════════════════════════════════╧═══════════════════════════

                         Proxmox Host (single node)
                ┌────────────────────────────────────────┐
                │  vmbr9 (isolated, 10.99.99.0/24)       │
                │                                        │
                │  ┌───────────┐    ┌────────────────┐   │
                │  │ VM 700    │    │ VM 701          │   │
                │  │ Kali Linux│    │ Windows 10      │   │
                │  │ .10       │    │ .20             │   │
                │  │           │    │ - Sysmon        │   │
                │  │ Nmap      │    │ - SentinelOne   │   │
                │  │ Hydra     │    │ - Atomic Red    │   │
                │  │ Metasploit│    │   Team          │   │
                │  └─────┬─────┘    └───────┬─────────┘   │
                │        └────────┬─────────┘             │
                │                 │                       │
                │          ┌──────┴───────┐               │
                │          │ VM 702       │               │
                │          │ Ubuntu .30   │               │
                │          │ Suricata NDR │               │
                │          └──────┬───────┘               │
                │                 │ Universal Forwarder   │
                │          ┌──────┴───────┐               │
                │          │ VM 703       │               │
                │          │ Ubuntu .40   │               │
                │          │ - OpenCTI    │               │
                │          │   (Docker)   │               │
                │          │ - Splunk Ent │               │
                │          │ - SSE        │               │
                │          └──────────────┘               │
                └────────────────────────────────────────┘
```

## VM specifications

| VMID | Name | OS | vCPU | RAM | Disk | Bridge | IP |
|---|---|---|---|---|---|---|---|
| 700 | demo-attacker-kali | Kali Linux | 2 | 4GB | 40GB | vmbr9 | 10.99.99.10 |
| 701 | demo-victim | Windows 10 | 4 | 8GB | 60GB | vmbr9 | 10.99.99.20 |
| 702 | demo-gateway | Ubuntu Server 22.04 | 2 | 4GB | 40GB | vmbr9 | 10.99.99.30 |
| 703 | demo-central | Ubuntu Server 22.04 | 4 | 16GB | 150GB | vmbr9 | 10.99.99.40 |

CPU type on all VMs: `host` (not the default compatibility baseline).

## Telegram SOCMINT collector placement

The collector script runs on **any machine with Python 3.9+ and internet access** — it connects to Telegram's MTProto servers (outbound) and pushes to OpenCTI's REST API (internal). In this lab it ran on the analyst's own workstation, not inside one of the VMs, since it needs persistent internet access and a Telegram session. It could alternatively run on VM 703 directly since that VM has NAT egress.

## Network isolation design

- `vmbr9`: Linux bridge with **no physical bridge ports** — isolated from production
- NAT masquerade for outbound internet only:
  ```
  post-up iptables -t nat -A POSTROUTING -s '10.99.99.0/24' -o vmbr0 -j MASQUERADE
  post-down iptables -t nat -D POSTROUTING -s '10.99.99.0/24' -o vmbr0 -j MASQUERADE
  ```
- All demo VMs get internet for feeds/updates/EDR check-in, but no inbound path from production

## Data flow summary

| Source | Transport | Destination | What flows |
|---|---|---|---|
| Telegram channels | MTProto → Python script → PyCTI REST | OpenCTI | IPv4 indicators with SOCMINT tags |
| AlienVault OTX | Docker connector (scheduled pull) | OpenCTI | Threat reports, indicators, malware objects |
| OpenCTI | Live Stream (SSE) | Splunk (via TA add-on) | STIX objects: indicators, markings, identities |
| Kali → Victim | TCP/UDP over vmbr9 | Suricata (via bridge flooding) | Raw packet capture → eve.json flow/alert events |
| Suricata eve.json | Splunk Universal Forwarder | Splunk indexer (port 9997) | Structured JSON flow/alert events |
| Splunk correlation | Lookup against OpenCTI-sourced IPs | Splunk alert | "Malicious IP Connection Detected" |
| Victim endpoint | SentinelOne agent → S1 cloud console | S1 dashboard | Host-based technique detections |

## Why Suricata instead of a basic IP/flow logger

A basic connection logger records IP A → IP B on port N. Suricata additionally:
- Classifies traffic against 50k+ live-updated signature rules (ET Open)
- Captures protocol-level metadata (TLS/JA3, DNS queries, HTTP headers, file hashes)
- Is the same category of tool as commercial NDR appliances (Corelight, etc.) — keeps the demo technically honest
