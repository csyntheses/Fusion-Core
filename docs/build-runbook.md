# Build Runbook

Step-by-step instructions to reproduce this lab on a single Proxmox VE node.

## Prerequisites

- Proxmox VE host, minimum 32GB RAM / 8 cores / 250GB free storage
- ISOs: Kali Linux, Windows 10, Ubuntu Server 22.04
- Splunk Enterprise trial/dev license (splunk.com)
- SentinelOne EDR license with API token generation access
- AlienVault OTX account (free, otx.alienvault.com)
- Telegram account + API credentials (my.telegram.org) for the SOCMINT collector
- Python 3.9+ on the machine running the Telegram collector

---

## Phase 1: Network foundation

Create an isolated Linux bridge on the Proxmox host:

1. **Datacenter → node → System → Network → Create → Linux Bridge**
2. Name: `vmbr9`, IPv4/CIDR: `10.99.99.1/24`, **leave Bridge ports empty**
3. Apply configuration

Add NAT egress:
```bash
# In /etc/network/interfaces under the vmbr9 block:
post-up iptables -t nat -A POSTROUTING -s '10.99.99.0/24' -o vmbr0 -j MASQUERADE
post-down iptables -t nat -D POSTROUTING -s '10.99.99.0/24' -o vmbr0 -j MASQUERADE
```

## Phase 2: Provision VMs

Create four VMs per the spec in [`architecture.md`](architecture.md). Key settings:
- Storage: ZFS pool (fast snapshots)
- Network: `vmbr9`, firewall disabled
- CPU Type: `host`
- Take `clean-baseline` snapshots after OS install

## Phase 3: Attacker (VM 700 — Kali)

```bash
sudo apt update && sudo apt full-upgrade -y
nmap --version && hydra -h && msfconsole --version
```

For the demo's "C2 server" simulation:
```bash
mkdir ~/fake-c2 && cd ~/fake-c2
sudo python3 -m http.server 80
```

## Phase 4: Gateway / Suricata (VM 702)

```bash
sudo apt update && sudo apt install -y suricata jq
sudo suricata-update
```

Edit `/etc/suricata/suricata.yaml` — see [`configs/suricata/`](../configs/suricata/) for the relevant excerpts.

```bash
sudo systemctl enable --now suricata
```

**Critical:** apply the bridge flood-fix or Suricata won't see unicast traffic:
```bash
# On the Proxmox HOST:
bridge link set dev tap700i0 learning off flood on
bridge link set dev tap701i0 learning off flood on
bridge link set dev tap702i0 learning off flood on
```
Automate via hookscript — see [`configs/proxmox/`](../configs/proxmox/).

## Phase 5: Victim (VM 701 — Windows 10)

**Sysmon:**
```powershell
.\Sysmon64.exe -accepteula -i sysmonconfig-export.xml
```

**SentinelOne:**
```powershell
.\SentinelOneInstaller.exe -t <site_token>
```

**Atomic Red Team:**
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
IEX (IWR 'https://raw.githubusercontent.com/redcanaryco/invoke-atomicredteam/master/install-atomicredteam.ps1' -UseBasicParsing)
Install-AtomicRedTeam -getAtomics
Import-Module "C:\AtomicRedTeam\invoke-atomicredteam\Invoke-AtomicRedTeam.psd1" -Force
```

**Disable Windows Firewall for demo traffic:**
```powershell
Set-NetFirewallProfile -Profile Domain,Public,Private -Enabled False
```

## Phase 6: Central Mgmt (VM 703 — OpenCTI + Splunk)

**Docker + OpenCTI:**
```bash
sudo apt install -y docker.io docker-compose-plugin git
git clone https://github.com/OpenCTI-Platform/docker.git ~/opencti-docker
cd ~/opencti-docker && cp .env.sample .env
```
Edit `.env` — see [`configs/opencti/.env.example`](../configs/opencti/.env.example). Key: `OPENCTI_HOST` must be the VM's real IP (not `localhost`), and `OPENCTI_ADMIN_TOKEN` must be a real UUID from `uuidgen`.

```bash
sudo docker compose up -d
```

Add AlienVault OTX connector — see [`configs/opencti/docker-compose-connector-example.yml`](../configs/opencti/).

**Create a Live Stream for Splunk integration:**
1. OpenCTI UI → Data → Data sharing → Live streams → Create
2. Name: `splunk-demo-feed`, optionally filter by entity type
3. Note the Stream ID (UUID) for the Splunk add-on configuration

**Splunk Enterprise:**
```bash
sudo dpkg -i splunk-<version>-linux-amd64.deb
sudo /opt/splunk/bin/splunk start --accept-license --run-as-root
sudo /opt/splunk/bin/splunk enable boot-start -user root
```

Install Splunk Security Essentials via Apps → Find More Apps (uses **Splunk.com** credentials, not local admin).

## Phase 7: Log ingestion

**Universal Forwarder on Gateway (702):**
```bash
sudo dpkg -i splunkforwarder-<version>.deb
sudo /opt/splunkforwarder/bin/splunk start --accept-license --run-as-root
sudo /opt/splunkforwarder/bin/splunk add forward-server 10.99.99.40:9997 --run-as-root
sudo /opt/splunkforwarder/bin/splunk add monitor /var/log/suricata/eve.json -sourcetype suricata:eve --run-as-root
```
On Splunk: Settings → Forwarding and receiving → Configure receiving → New Receiving Port → `9997`

## Phase 8: Telegram SOCMINT collector

This runs on **any machine with Python 3.9+ and internet access** (analyst workstation, or VM 703 itself).

```bash
cd collectors/telegram-socmint
pip install -r requirements.txt
cp config/config.example.json config/config.json
```

Edit `config/config.json`:
- `telegram.api_id` / `telegram.api_hash`: from my.telegram.org
- `telegram.channels`: list of channel names to monitor
- `opencti.url`: `http://10.99.99.40:8080`
- `opencti.token`: your OpenCTI admin API token

```bash
python telegram_socmint_collector.py
```

First run prompts for Telegram phone number + verification code (one-time auth, saved in a session file). After that, it runs continuously, monitoring specified channels for IPv4 indicators and pushing them to OpenCTI as STIX 2.1 indicators with `SOCMINT`, `Telegram`, and `Threat-Intel` tags.

**Demo simulation:** post a message containing your Kali attacker IP (`10.99.99.10`) to a monitored Telegram channel → collector picks it up → pushes to OpenCTI as a tagged indicator → OpenCTI live stream delivers it to Splunk → Splunk correlates any Suricata flow matching that IP.

## Phase 9: Threat intel correlation

**CSV lookup approach (reliable, recommended as primary):**
1. Pull IPs from OpenCTI (including SOCMINT-sourced ones)
2. Build `malicious_ips.csv` — see [`configs/splunk/malicious_ips.csv.example`](../configs/splunk/)
3. Upload to Splunk, create lookup definition with CIDR match type if needed
4. Correlation search — see [`configs/splunk/correlation_search.spl`](../configs/splunk/)
5. Save as Alert

**Live OpenCTI stream approach (optional, more complex):**
Install `TA-opencti-for-splunk-enterprise`, configure with the Live Stream ID, set to Index mode.
See [`docs/troubleshooting-log.md`](troubleshooting-log.md) item #8 for the full debugging path.

## Phase 10: OpenCTI threat actor profile (demo narrative)

Build a curated threat actor profile to give the demo a compelling story:
1. Create threat actor: e.g., `APT-NG`
2. Add sector targeting: `Defense`
3. Add country targeting: `Nigeria` (or relevant to client)
4. Create IPv4 indicator for your Kali IP, link via "Indicates" relationship to the actor
5. This gives you a visual relationship graph and a rich context page to show alongside Splunk alerts

---

## Final rehearsal checklist

- [ ] Revert all VMs to post-tooling snapshots
- [ ] Reapply bridge flood-fix (or confirm hookscript applied it)
- [ ] Confirm Suricata is `active (running)` — has silently stopped without warning in testing
- [ ] Confirm Universal Forwarder shows `Active` to Splunk
- [ ] Telegram SOCMINT collector running, connected to monitored channel
- [ ] Python HTTP server running on Kali port 80 (`sudo python3 -m http.server 80`)
- [ ] Run one full end-to-end test
- [ ] Have a backup screen recording of a clean successful run
