#!/usr/bin/env bash
# Last step of the image build: removes everything that must not be the same on every appliance.
# Usage: seal.sh <ssh user of the build>
# Author: Nexterday (https://github.com/Nexterday)
# Copyright (c) 2026 ETH Zurich
# License: GNU General Public License v3.0 (GPL-3.0)
set -euxo pipefail

# The password of the build is public. It works on the console only, and has to be changed there.
printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\n' > /etc/ssh/sshd_config.d/01-seb-appliance.conf
chage -d 0 "$1"

# Every appliance gets its own SSH host keys and machine id at the first boot.
rm -f /etc/ssh/ssh_host_*
install -d /etc/systemd/system/ssh.service.d
printf '[Service]\nExecStartPre=\nExecStartPre=/usr/bin/ssh-keygen -A\nExecStartPre=/usr/sbin/sshd -t\n' \
  > /etc/systemd/system/ssh.service.d/10-host-keys.conf
truncate -s 0 /etc/machine-id

rm -rf /tmp/seb-wizard-src /var/lib/seb-server /etc/issue.d/50-seb-server.issue /root/.cache/go-build
if command -v cloud-init > /dev/null; then
  cloud-init clean --logs
fi
