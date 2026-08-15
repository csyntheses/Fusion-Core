#!/bin/bash
# flood-fix-hookscript.sh — Proxmox VM hookscript
# Automatically applies bridge flood-fix on VM start.
#
# INSTALL:
#   cp flood-fix-hookscript.sh /var/lib/vz/snippets/
#   chmod +x /var/lib/vz/snippets/flood-fix-hookscript.sh
#   qm set 700 --hookscript local:snippets/flood-fix-hookscript.sh
#   qm set 701 --hookscript local:snippets/flood-fix-hookscript.sh
#   qm set 702 --hookscript local:snippets/flood-fix-hookscript.sh

VMID="$1"
PHASE="$2"
RELEVANT_VMIDS=("700" "701" "702")

if [ "$PHASE" == "post-start" ]; then
    for id in "${RELEVANT_VMIDS[@]}"; do
        if [ "$VMID" == "$id" ]; then
            sleep 2
            bridge link set dev "tap${VMID}i0" learning off flood on
            logger "flood-fix-hookscript: applied to tap${VMID}i0"
        fi
    done
fi
