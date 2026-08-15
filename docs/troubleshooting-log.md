# Troubleshooting Log

Real issues hit while building this lab, documented here because the fixes weren't obvious.

---

## 1. Suricata not seeing unicast traffic between VMs on the same Proxmox bridge

**Symptom:** Suricata logs only showed broadcast traffic (NetBIOS), never the Kali→Victim unicast flows.

**Root cause:** Linux bridge in Proxmox behaves like a switch — learns MAC-to-port mappings and forwards unicast directly between source/destination ports. The sensor VM's port never receives a copy.

**Fix (on Proxmox host):**
```bash
bridge link set dev tap700i0 learning off flood on
bridge link set dev tap701i0 learning off flood on
bridge link set dev tap702i0 learning off flood on
```
Resets on every VM restart — automate via hookscript (`configs/proxmox/flood-fix-hookscript.sh`).

---

## 2. Suricata silently stopped without warning

**Symptom:** Hours into testing, zero logs. `systemctl status` showed service had stopped much earlier.

**Fix:** `systemctl restart suricata`. Added as first troubleshooting step in any "no logs" investigation.

---

## 3. AlienVault OTX connector date-parsing bug

**Symptom:** `ValueError: unconverted data remains: Z`

**Root cause:** Connector's parser doesn't handle trailing `Z` (UTC suffix) in timestamps.

**Fix:** `ALIENVAULT_PULSE_START_TIMESTAMP=2020-01-01T00:00:00.000` (no trailing Z).

---

## 4. Corrupted connector state after failed first run

**Symptom:** Date parsing error persisted after fixing the config value.

**Root cause:** Connector wrote a corrupted state value to OpenCTI on its first (failing) run, then read it back on restart.

**Fix:** Generate a new `CONNECTOR_ID` via `uuidgen`, fully remove old container, redeploy.

---

## 5. Docker Compose YAML pasted into .env file

**Symptom:** `.env` file broke with invalid syntax.

**Root cause:** Connector service definition (YAML for `docker-compose.yml`) was pasted into `.env` (which only holds `KEY=value` pairs).

**Fix:** Keep them separate. Always validate with `docker compose config` before `docker compose up`.

---

## 6. Splunk local admin vs Splunk.com account confusion

**Symptom:** "Find More Apps" rejected credentials.

**Root cause:** The local admin account (created during install) is separate from the Splunk.com account (needed for Splunkbase downloads).

**Fix:** Use Splunk.com credentials, or download `.tgz` manually and install via Apps → Manage Apps → Install from file.

---

## 7. OpenCTI Synchronizer vs Live Stream confusion

**Symptom:** Configured what appeared to be a stream for Splunk, but the form asked for a "Remote OpenCTI URL."

**Root cause:** Two different features in similar locations: **Data → Ingestion → OpenCTI Streams** (Synchronizer, pulls FROM remote) vs **Data → Data sharing → Live streams** (exposes THIS instance's data to external consumers).

**Fix:** Navigate to Data Sharing → Live Streams, not Ingestion.

---

## 8. OpenCTI Splunk add-on: enabled but zero data landing

**Symptom:** Input showed "Enabled," Python process running, using CPU — but no events in Splunk.

**Debugging path:**
1. KV Store confirmed healthy — not the issue
2. Found add-on's dedicated log file (`ta-opencti-for-splunk-enterprise_opencti-ingest.log`) — not in generic `python.log`
3. Found `lookup() argument must be str, not None` error — traced to empty `MARKING_DEFs`/`IDENTITY_DEFs` caching dicts
4. Discovered multiple stale zombie Python processes from earlier disable/enable cycles
5. Confirmed account config WAS actually saved (the UI looping was cosmetic, REST API query showed populated values)

**What worked:** Kill all stale processes (`pkill -9 -f opencti_stream.py`), full clean Splunk restart, re-enable input. Also: remove the narrow entity-type filter on the OpenCTI Live Stream so marking/identity definition events can flow through (the add-on needs these to build its internal reference caches).

---

## 9. SentinelOne → Splunk integration — not resolved

**Symptom:** S1 add-on authenticated (confirmed via direct `curl` API test), token scoped correctly, S1 console showed live alerts — but Splunk add-on returned only stale/unrelated events.

**Not fully isolated:** likely site-ID scoping, endpoint-selection (Threats vs Alerts vs Activities are separate API categories), or polling-interval mismatch.

**Workaround:** SentinelOne's native console shown directly for EDR capability. Normal SOC workflow.

**If picking this up again:** compare the exact API endpoint the add-on's Python source calls against the token's specific permission scope.
