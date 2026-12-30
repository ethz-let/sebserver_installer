# SEB Server 3.0 Turnkey Appliance & Setup Wizard Suite

## 1. Why This Installer Suite Was Created

Deploying the official [SEB Server 3.0](https://github.com/SafeExamBrowser/seb-server-setup) stack requires SSH access, manual editing of `.env` variables, generating database and internal service secrets, configuring reverse proxy TLS rules (including long WebSocket timeouts), and reading container startup logs to retrieve initial credentials.

This repository wraps the official `seb-server-setup` Docker Compose stack in a **first-run setup wizard, post-boot OAuth2 API provisioner, offline Packer VM appliance builder, and CI/CD Moodle regression & load-testing harness**. It does **not** modify SEB Server's core Java codebase; instead, it automates Day-0 deployment and automated testing around it.

### What It Offers Beyond Standard `seb-server-setup`

| Capability | Standard `seb-server-setup` | This Turnkey Installer & Test Suite |
| :--- | :--- | :--- |
| **Initial Configuration** | Manual editing of `.env` files over SSH. | Guided 4-step Bootstrap 5 Light web wizard (`Go`, `Python`, or `Node.js` backend) + headless `POST /api/deploy` REST API. |
| **Air-Gapped / Offline UI** | N/A | Zero-CDN local vendor assets (`ui/vendor/`) + Docker images stored in the VM image. |
| **Secret Generation** | Manual password creation for `SEBSERVER_PWD` and `DB_SA_PWD`. | Random internal database and service secrets, written to `.env` (mode 600). The other settings of the official `.env` are kept. |
| **Post-Boot LMS & Institution Setup** | Manual login, password discovery via `docker logs`, and manual UI entry. | `post_boot_bootstrap.py` creates the account for exams, registers, tests and activates the LMS (Moodle, OpenOlat, Open edX or ANS), and then removes the setup passwords from the server files. |
| **Appliance Lifecycle** | Manual `docker compose` management. | Self-disabling `systemd` first-boot unit (`seb-firstboot-wizard.service`), dynamic `/etc/issue` console IP banner, and Packer `.ova` / `.qcow2` templates. |
| **CI/CD Regression & Load Testing** | Manual test setup. | Ephemeral `docker-compose.test.yml` Moodle environment, a GitHub Actions workflow, and `mock_seb_client.py` with concurrent exam-spike benchmarking (`--concurrent-students`). |

---

## 2. Target Audience & Neutral Deployment Decision Guide

Different educational setups have different operational constraints. Choose the approach that matches your institution's scale and IT capabilities:

### Option A: Built-In LMS SEB Integration (No SEB Server Needed)
* **Best For:** Individual teachers, small schools, or departments using Moodle, OpenOlat, or Open edX that only need browser lockdown settings per quiz.
* **Why:** Modern LMS platforms natively generate `.seb` configuration files and verify browser keys without running any extra server infrastructure.
* **Trade-Off:** No live proctor dashboard, no live screen proctoring screenshots, and no remote quit/lock commands.

### Option B: Standard and Official `seb-server-setup` Docker Compose
* **Best For:** Universities and colleges with Linux/Docker system administrators who already manage reverse proxies, backups, and upgrades via Git and Docker Compose.
* **Why:** Minimal moving parts, direct upstream alignment, and straightforward upgrades by pulling updated `.env` / `docker-compose.yml` templates.
* **Trade-Off:** Requires command-line familiarity during initial setup and manual post-install REST/UI configuration.

### Option C: This Turnkey Setup Wizard & VM Appliance
* **Best For:**
  * High schools, vocational schools, or exam labs importing a pre-built VMware `.ova` or Proxmox `.qcow2` appliance into an isolated or air-gapped network.
  * Managed hosting teams or QA engineers spinning up repeatable SEB Server instances automatically in CI/CD pipelines.
* **Why:** Eliminates manual `.env` editing, pre-caches Docker images for offline deployment, displays the appliance IP directly on the VM console (`/etc/issue`), and disables the setup wizard automatically after provisioning.
* **Trade-Off:** Ongoing maintenance (OS patching, database backups, and major SEB Server upgrades) still requires basic VM/Docker administration.

---

## 3. Repository Structure

```text
.github/workflows/build-appliance.yml   Lint, unit tests, builds and template checks
bootstrap/deploy.py                     Checks the input, writes the configuration, starts SEB Server
bootstrap/post_boot_bootstrap.py        Second account, LMS connection, removal of the setup passwords
ci/docker-compose.test.yml              Moodle with MariaDB for tests
ci/seed-moodle.sh                       Installs that Moodle and prints a web service token
ci/mock_seb_client.py                   Simulated SEB client and load test
docs/TEST_PLAN.md                       Test cases and test data
go-installer/  nodejs-installer/  python-installer/
                                        Three versions of the wizard. All of them call bootstrap/deploy.py
packer/                                 Template and scripts for the VM image (.ova and .qcow2)
reverse-proxy/                          Examples for Caddy and nginx
systemd/                                Units for the wizard and the step after it
tests/test_deploy.py                    Unit tests
ui/                                     Page of the wizard, no external files
```

---

## 4. Quick Start

### A. Wizard on an existing server

Needed: Linux, Docker with Compose 2.24.4 or later, Python 3.9 or later, and root rights.

```bash
sudo git clone --branch v3.0.2 https://github.com/SafeExamBrowser/seb-server-setup.git /opt/seb-server-setup
sudo git clone https://github.com/ethz-let/sebserver_installer.git /opt/sebserver_installer
```

Start one of the three versions from its own folder:

```bash
# Go
cd /opt/sebserver_installer/go-installer && sudo go build -o seb-wizard main.go && sudo EXIT_ON_DEPLOY=1 ./seb-wizard

# Python
cd /opt/sebserver_installer/python-installer && sudo python3 -m venv venv && sudo venv/bin/pip install -r requirements.txt
sudo EXIT_ON_DEPLOY=1 venv/bin/python app.py

# Node.js
cd /opt/sebserver_installer/nodejs-installer && sudo npm install && sudo EXIT_ON_DEPLOY=1 node server.js
```

The wizard prints a setup code and listens on `127.0.0.1:8088` only. From another computer, use an SSH tunnel and open `http://localhost:8088`:

```bash
ssh -L 8088:127.0.0.1:8088 user@server
```

After the wizard has finished:

```bash
sudo python3 /opt/sebserver_installer/bootstrap/post_boot_bootstrap.py
```

SEB Server listens on `127.0.0.1:8080`. Set up HTTPS with one of the files in `reverse-proxy/`. With `WIZARD_CADDYFILE=/etc/caddy/Caddyfile` the wizard writes the Caddy configuration itself and keeps a copy of the old one.

### B. VM image

```bash
cd packer
packer init build-ova.pkr.hcl
packer build build-ova.pkr.hcl
```

`packer/scripts/provision.sh` can also be run on a fresh Ubuntu 24.04 server. It installs Docker, Caddy, the official setup and the wizard:

```bash
sudo bash packer/scripts/provision.sh "$PWD"
sudo systemctl start seb-firstboot-wizard
```

The console of the machine shows the address of the wizard and the setup code. In this variant the wizard can be reached from the network, and the page uses HTTP. **Do the setup in a network you trust**, because the passwords typed in are not encrypted on the way. The wizard switches itself off after a successful setup and does not start again.

### C. Accounts

SEB Server does not allow the server administrator to manage exams. The setup therefore creates two accounts with the same password:

| Account | For |
| :--- | :--- |
| the name chosen in the wizard, e.g. `sebserver-admin` | Server, institutions and user accounts |
| the same name with `-exams` | Exams, LMS connections, SEB configurations and monitoring |

Change the password of each account after the first login.

### D. Settings of the wizard

| Variable | Default | Meaning |
| :--- | :--- | :--- |
| `SEB_SETUP_DIR` | `/opt/seb-server-setup` | Folder of the official setup |
| `STAMP_FILE` | `/var/lib/seb-server/.wizard-completed` | Written after success. While it exists, the wizard refuses to start |
| `WIZARD_HOST`, `WIZARD_PORT` | `127.0.0.1`, `8088` | Address of the wizard |
| `WIZARD_SETUP_CODE` | random | Fixed setup code, for automatic installations |
| `SETUP_CODE_FILE` | not set | File that receives the setup code |
| `WIZARD_CADDYFILE` | not set | Caddy configuration to write |
| `EXIT_ON_DEPLOY` | `0` | `1` ends the wizard after success |

### E. When something fails

- The wizard shows the error and can be used again. Generated secrets are kept.
- "There is a database already": the volume belongs to an earlier installation. Restore its `.env`, or remove the volume if the data is not needed.
- Step after the wizard: `journalctl -u seb-bootstrap`, then `sudo systemctl restart seb-bootstrap`.
- SEB Server itself: `docker logs seb-webservice`.

---

## 5. Automated & Regression Testing with Moodle (CI/CD Usage)

This suite also acts as a headless test harness for automated end-to-end (E2E) and performance regression pipelines with Moodle, OpenOlat, or Open edX.

### Steps

1. **Start Moodle.** `MOODLE_SRC` is a folder with the Moodle source code. For versions before 5.1, also set `MOODLE_DOCROOT=/var/www/html`.
   ```bash
   MOODLE_SRC=/path/to/moodle docker compose -f ci/docker-compose.test.yml up -d
   docker exec seb-test-moodle bash /usr/local/bin/seed-moodle.sh
   ```
   The last line of the output is the token. It works for a Moodle that is used for tests only.
2. **Install SEB Server without the page.** Start the wizard with a known `WIZARD_SETUP_CODE`. SEB Server must be able to reach the address in `lmsUrl` from its container.
   ```bash
   curl -fsS -X POST http://localhost:8088/api/deploy \
     -H "X-Setup-Code: $WIZARD_SETUP_CODE" -H "Content-Type: application/json" \
     -d '{
       "instName": "CI Regression University",
       "adminUser": "sebserver-admin",
       "adminPwd": "'"$ADMIN_PASSWORD"'",
       "domainName": "localhost",
       "tlsMode": "internal",
       "enableSps": false,
       "lmsType": "MOODLE",
       "lmsUrl": "http://moodle",
       "lmsToken": "'"$MOODLE_TOKEN"'"
     }'
   sudo python3 bootstrap/post_boot_bootstrap.py
   ```
   The answer is `{"ok": true, "message": "..."}`. Unknown fields are refused. `lmsType` is `NONE`, `MOODLE`, `MOODLE_PLUGIN` (needs `quizaccess_sebserver` in Moodle), `OPEN_OLAT`, `OPEN_EDX` or `ANS_DELFT`. The last three take `lmsUser` and `lmsSecret` instead of `lmsToken`.
3. **Prepare an exam** in SEB Server with the `-exams` account: import a quiz, create and activate a client configuration for starting an exam. The simulated client needs the client name and secret of that configuration.
4. **One client, including quit by the supervisor.** `SEBSERVER_PWD` is in the `.env` of the official setup.
   ```bash
   python3 ci/mock_seb_client.py --base-url http://localhost:8080/seb-web --exam-id 1 \
     --client-id "$CLIENT_ID" --client-secret "$CLIENT_SECRET" --pings 3 \
     --test-proctor-quit --admin-user sebserver-admin-exams --admin-password "$ADMIN_PASSWORD" \
     --admin-client-secret "$SEBSERVER_PWD"
   ```
5. **Many clients at once.** Prints the response times as JSON. `--max-p95-handshake-ms` sets a limit for a pass.
   ```bash
   python3 ci/mock_seb_client.py --base-url http://localhost:8080/seb-web --exam-id 1 \
     --client-id "$CLIENT_ID" --client-secret "$CLIENT_SECRET" \
     --concurrent-students 50 --ramp-up 3 --pings 5
   ```

### CI Caveats
* **Mocking vs. Desktop SEB:** Real Safe Exam Browser desktop clients block automated UI drivers by design. Use `ci/mock_seb_client.py` to test `/exam-api/v1/handshake`, `/exam-api/v1/event`, `/exam-api/v1/ping`, and `SEB_QUIT` flows in CI.
* **Startup Timeouts:** Allow `120–180s` for initial Java Spring Boot + MariaDB schema initialization in CI runners.

---

## 6. Quality

State of the unreleased version, tested with SEB Server 3.0.2 and Moodle 5.3.2.

| What | How much |
| :--- | :--- |
| Unit tests | 10 tests, Python 3.9 and 3.12 |
| Complete installations | 2 on a clean Ubuntu 24.04: one through the page, one through the API |
| Moodle | Wrong token, missing plugin and working connection; one quiz imported as an exam |
| Simulated students | 1 with quit by the supervisor, 50 at the same time without an error |
| Security checks | Missing and wrong setup code, requests from other sites, oversized and malformed input, second setup, passwords left on the server |

Not tested: building and starting the VM image, certificates of Let's Encrypt, the real Safe Exam Browser, the other LMS types, and sending of screenshots for screen proctoring. SEB Server ran under emulation, so no response times are given here. The checks do not replace a trial on your own server.

The cases are in [docs/TEST_PLAN.md](docs/TEST_PLAN.md).

---

## 7. License & Copyright

**Author:** [Nexterday](https://github.com/Nexterday)  
**Copyright:** © 2026 ETH Zurich  
**License:** GNU General Public License v3.0 (GPL-3.0)

This program is free software: you can redistribute it and/or modify it under the terms of the **GNU General Public License v3.0 (GPL-3.0)** as published by the Free Software Foundation. See `LICENSE` for full terms.
