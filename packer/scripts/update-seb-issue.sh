#!/usr/bin/env bash
# Shows on the VM console how to reach the setup wizard, and later SEB Server.
# Author: Nexterday (https://github.com/Nexterday)
# Copyright (c) 2026 ETH Zurich
# License: GNU General Public License v3.0 (GPL-3.0)
set -euo pipefail

ISSUE=/etc/issue.d/50-seb-server.issue
STAMP=/var/lib/seb-server/.wizard-completed
CODE_FILE=/run/seb-server-wizard/setup-code

[ -d /etc/issue.d ] || exit 0

if [ -f "$STAMP" ]; then
  domain=$(sed -n 's/^DNS_NAME=//p' /opt/seb-server-setup/docker/prod/bundled/.env)
  printf 'SEB Server: https://%s\n\n' "$domain" > "$ISSUE"
else
  # The wizard writes the code right after its start.
  for _ in $(seq 20); do
    [ -s "$CODE_FILE" ] && break
    sleep 0.5
  done
  # agetty replaces \4 with the current IPv4 address.
  printf 'SEB Server setup: http://\\4:8088\nSetup code: %s\n\n' "$(cat "$CODE_FILE")" > "$ISSUE"
fi
# Only the console may show the code, and agetty reads it as root.
chmod 600 "$ISSUE"
