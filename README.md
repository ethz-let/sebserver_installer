# SEB Server setup wizard

Installs [SEB Server 3.0](https://github.com/SafeExamBrowser/seb-server-setup) through a web page, without editing settings files.
The page opens once, asks for what it needs, starts the official containers and then closes for good.

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/table-facts-dark.svg"><img src="docs/images/table-facts-light.svg" width="100%" alt="Facts. The state is a development version without a release. It installs SEB Server 3.0.2 with the unchanged official containers. It needs a Linux server with Docker, and Python 3.9 or later. It is maintained by ETH Zurich. The licence is GNU GPL v3."></picture>

> **Not tested yet:** building and starting the VM image, and an exam with the real Safe Exam Browser.
> [Section 7](#7-verification) lists what was tested.

The official setup is a set of containers. Whoever installs it edits a settings file over SSH, chooses passwords for the database and the
services, sets up HTTPS, and looks for the first login in the log. The wizard does these steps. It does not change SEB Server itself.

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/figure-1-dark.svg"><img src="docs/images/figure-1-light.svg" width="100%" alt="Figure 1. Three phases of an installation: fill in, start, in use. The setup page is open while it is filled in and then closed for good. The passwords typed in are kept in files on the server only during the start and are then removed. SEB Server starts in the second phase, when accounts and the LMS connection are set up. In the third phase it is in use over HTTPS."></picture>

*Figure 1. One installation with* `provision.sh`. *The setup page and the passwords typed into it exist only as long as they are needed.*

## 1 Do you need it?

There are three ways to use Safe Exam Browser with a learning platform. The third one is this repository.

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/table-choice-dark.svg"><img src="docs/images/table-choice-light.svg" width="100%" alt="Three ways. SEB functions of the learning platform: for quizzes that only have to be locked to SEB. There is no extra server, but also no live monitoring and no remote quit. Official SEB Server setup: for administrators who know Linux and Docker. It has the fewest parts, but is configured by hand. This wizard: for schools and exam labs without much Docker experience, and for repeated installations. It is guided, but it is one more part to understand."></picture>

After the installation, all SEB Servers need the same care. Updates of the system, backups of the database and new versions of SEB Server
remain the work of an administrator. The [reference](docs/reference.md) compares the official setup and the wizard point by point.

## 2 Where to start

| Your situation | Start here |
|---|---|
| A fresh Ubuntu 24.04 server | [Section 3](#3-a-fresh-server) |
| A Linux server with Docker that is in use already | [Section 4](#4-an-existing-server) |
| VMware or Proxmox | [Section 5](#5-vm-image), not tested yet |
| Automatic tests with Moodle | [Tests with Moodle and simulated students](docs/ci-testing.md) |
| Something went wrong | [When something fails](docs/reference.md#when-something-fails) |

## 3 A fresh server

Run these commands in a copy of this repository on Ubuntu 24.04. The script installs Docker, Caddy, the official setup and the wizard:

```bash
sudo bash packer/scripts/provision.sh "$PWD"
sudo systemctl start seb-firstboot-wizard
```

The console of the machine shows the address of the wizard and a setup code. The page asks for the institution, an administrator, the
host name and, if you like, a connection to Moodle, OpenOlat, Open edX or ANS.

In this variant the wizard can be reached from the network, and the page uses HTTP. **Do the setup in a network you trust**, because the
passwords typed in are not encrypted on the way.

### Two accounts

SEB Server does not allow the server administrator to manage exams. The setup therefore creates two accounts with the same password:

| Account | For |
| :--- | :--- |
| the name chosen in the wizard, e.g. `sebserver-admin` | Server, institutions and user accounts |
| the same name with `-exams` | Exams, LMS connections, SEB configurations and monitoring |

Change the password of each account after the first login.

## 4 An existing server

Needed: Linux, Docker with Compose 2.24.4 or later, Python 3.9 or later, and root rights.

```bash
sudo git clone --branch v3.0.2 https://github.com/SafeExamBrowser/seb-server-setup.git /opt/seb-server-setup
sudo git clone https://github.com/ethz-let/sebserver_installer.git /opt/sebserver_installer
```

The wizard exists in three versions with the same page and the same answers. Start the one whose language is on your server:

```bash
# Go
cd /opt/sebserver_installer/go-installer && sudo go build -o seb-wizard main.go && sudo EXIT_ON_DEPLOY=1 ./seb-wizard

# Python
cd /opt/sebserver_installer/python-installer && sudo python3 -m venv venv && sudo venv/bin/pip install -r requirements.txt
sudo EXIT_ON_DEPLOY=1 venv/bin/python app.py

# Node.js
cd /opt/sebserver_installer/nodejs-installer && sudo npm install && sudo EXIT_ON_DEPLOY=1 node server.js
```

The wizard prints a setup code and listens on `127.0.0.1:8088` only. From another computer, use an SSH tunnel and open
`http://localhost:8088`:

```bash
ssh -L 8088:127.0.0.1:8088 user@server
```

When the wizard has finished, run the second step. It creates the [account for exams](#two-accounts), connects the learning platform and
removes the setup passwords:

```bash
sudo python3 /opt/sebserver_installer/bootstrap/post_boot_bootstrap.py
```

SEB Server now listens on `127.0.0.1:8080`. Set up HTTPS with one of the files in [reverse-proxy](reverse-proxy). With
`WIZARD_CADDYFILE=/etc/caddy/Caddyfile` the wizard writes the Caddy configuration itself and keeps a copy of the old one. All settings are
in the [reference](docs/reference.md#settings-of-the-wizard).

## 5 VM image

```bash
cd packer
packer init build-ova.pkr.hcl
packer build build-ova.pkr.hcl
```

The template is meant to produce an `.ova` file for VMware and a `.qcow2` file for Proxmox, with the container images inside for networks
without internet access. So far only the template has been checked, not the image.

## 6 Security

- Every action of the wizard needs the setup code. The code is valid until the setup is complete.
- After a successful setup the wizard does not start again.
- Passwords for the database and the services are random. They are kept in the `.env` file of the official setup, readable for root only.
  Include this file in the backup.
- The administrator password and the LMS secrets are removed from files, container settings and logs at the end.
- SEB Server is published on `127.0.0.1:8080` only. Other computers reach it through HTTPS.

Please report vulnerabilities privately, as described in [SECURITY.md](SECURITY.md).

## 7 Verification

State of the unreleased version, tested with SEB Server 3.0.2 and Moodle 5.3.2.

| What | Result |
| :--- | :--- |
| Unit tests | 10 tests, Python 3.9 and 3.12 |
| Complete installations | 2 on a clean Ubuntu 24.04: one through the page, one through the API |
| Moodle | Wrong token, missing plugin and working connection; one quiz imported as an exam |
| Simulated students | 1 with quit by the supervisor, 50 at the same time without an error |
| Security checks | Missing and wrong setup code, requests from other sites, oversized and malformed input, second setup, passwords left on the server |

Not tested: building and starting the VM image, certificates of Let's Encrypt, the real Safe Exam Browser, the other LMS types, and
sending of screenshots for screen proctoring. SEB Server ran under emulation, so no response times are given here. The checks do not
replace a trial on your own server. The cases are in the [test plan](docs/TEST_PLAN.md).

## 8 Licence and credits

**Author:** [Nexterday](https://github.com/Nexterday)  
**Copyright:** © 2026 ETH Zurich  
**License:** GNU General Public License v3.0 (GPL-3.0)

This program is free software: you can redistribute it and/or modify it under the terms of the **GNU General Public License v3.0 (GPL-3.0)** as published by the Free Software Foundation. See `LICENSE` for full terms.

SEB Server and its official setup are projects of their own, see [seb-server](https://github.com/SafeExamBrowser/seb-server) and
[seb-server-setup](https://github.com/SafeExamBrowser/seb-server-setup).

| State of the project | |
|---|---|
| Automatic checks | [![Checks](https://github.com/ethz-let/sebserver_installer/actions/workflows/build-appliance.yml/badge.svg?branch=main)](https://github.com/ethz-let/sebserver_installer/actions/workflows/build-appliance.yml?query=branch%3Amain) |
| Changes and contributions | [CHANGELOG.md](CHANGELOG.md), [CONTRIBUTING.md](CONTRIBUTING.md) |
