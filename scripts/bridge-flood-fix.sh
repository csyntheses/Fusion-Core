#!/bin/bash
# bridge-flood-fix.sh — Run on the PROXMOX HOST (not inside any VM)
#
# Forces hub-like flooding on specified tap interfaces so a passive
# NDR/IDS sensor VM can see unicast traffic between other VMs on the
# same Linux bridge. See docs/troubleshooting-log.md item #1.

set -euo pipefail

TAP_INTERFACES=("tap700i0" "tap701i0" "tap702i0")

for tap in "${TAP_INTERFACES[@]}"; do
    if ip link show "$tap" &>/dev/null; then
        bridge link set dev "$tap" learning off flood on
        echo "[OK] $tap: learning off, flood on"
    else
        echo "[SKIP] $tap not found (VM may not be running)"
    fi
done
