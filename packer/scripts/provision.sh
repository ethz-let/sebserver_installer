#!/usr/bin/env bash
# Installs Docker, Caddy, the official SEB Server setup and the wizard on Ubuntu 24.04. Run as root.
# Usage: provision.sh <folder with the files of this repository>
# Author: Nexterday (https://github.com/Nexterday)
# Copyright (c) 2026 ETH Zurich
# License: GNU General Public License v3.0 (GPL-3.0)
set -euxo pipefail

SRC=$1
SETUP_REF=${SEB_SETUP_REF:-v3.0.2}
PREPULL=${PREPULL_IMAGES:-true}
export DEBIAN_FRONTEND=noninteractive HOME=/root

apt-get update
apt-get install -y ca-certificates curl docker.io docker-compose-v2 caddy python3 git golang-go
systemctl enable --now docker caddy

if [ ! -d /opt/seb-server-setup/.git ]; then
  git clone --depth 1 --branch "$SETUP_REF" https://github.com/SafeExamBrowser/seb-server-setup.git /opt/seb-server-setup
fi

install -d /opt/seb-server-wizard/bootstrap /opt/seb-server-wizard/scripts /etc/issue.d
(cd "$SRC/go-installer" && CGO_ENABLED=0 go build -trimpath -o /opt/seb-server-wizard/seb-wizard main.go)
cp -R "$SRC/ui" /opt/seb-server-wizard/
install -m 0755 "$SRC"/bootstrap/*.py /opt/seb-server-wizard/bootstrap/
install -m 0755 "$SRC/packer/scripts/update-seb-issue.sh" /opt/seb-server-wizard/scripts/
install -m 0644 "$SRC"/systemd/*.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable seb-firstboot-wizard.service seb-bootstrap.service

# With the images on the disk, the first start works without internet access.
if [ "$PREPULL" = true ]; then
  (cd /opt/seb-server-setup/docker/prod/bundled && docker compose pull --quiet)
fi
