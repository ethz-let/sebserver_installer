# SEB Server 3.0 Turnkey Appliance & Setup Wizard Suite

**Author:** [Nexterday](https://github.com/Nexterday)  
**Copyright:** © 2026 ETH Zurich  
**License:** GNU General Public License v3.0 (GPL-3.0)

---

## 1. Why This Installer Suite Was Created

Deploying the official [SEB Server 3.0](https://github.com/SafeExamBrowser/seb-server-setup) stack requires SSH access, manual editing of `.env` variables, generating database and internal service secrets, configuring reverse proxy TLS rules (including long WebSocket timeouts), and reading container startup logs to retrieve initial credentials.

This repository wraps the official `seb-server-setup` Docker Compose stack in a **first-run setup wizard, post-boot OAuth2 API provisioner, offline Packer VM appliance builder, and CI/CD Moodle regression & load-testing harness**. It does **not** modify SEB Server's core Java codebase; instead, it automates Day-0 deployment and automated testing around it.

### What It Offers Beyond Standard `seb-server-setup`

| Capability | Standard `seb-server-setup` | This Turnkey Installer & Test Suite |
| :--- | :--- | :--- |
| **Initial Configuration** | Manual editing of `.env` files over SSH. | Guided 4-step Bootstrap 5 Light web wizard (`Go`, `Python`, or `Node.js` backend) + headless `POST /api/deploy` REST API. |
| **Air-Gapped / Offline UI** | N/A | Zero-CDN local vendor assets (`ui/vendor/`) + `--pull never` pre-cached Docker image mode. |
| **Secret Generation** | Manual password creation for `SEBSERVER_PWD` and `DB_SA_PWD`. | Automatic cryptographically random 32-character internal database and service secrets (`chmod 600 .env`). |
| **Post-Boot LMS & Institution Setup** | Manual login, password discovery via `docker logs`, and manual UI entry. | Automated OAuth2 authentication (`post_boot_bootstrap.py`) creating the Institution and registering/activating Moodle, OpenOlat, Open edX, or ANS. |
| **Appliance Lifecycle** | Manual `docker compose` management. | Self-disabling `systemd` first-boot unit (`seb-firstboot-wizard.service`), dynamic `/etc/issue` console IP banner, and Packer `.ova` / `.qcow2` templates. |
| **CI/CD Regression & Load Testing** | Manual test setup. | Ephemeral `docker-compose.test.yml` Moodle environment, GitHub Actions workflows, and `mock_seb_client.py` with concurrent exam-spike benchmarking (`--concurrent-students`). |

---

## 2. Target Audience & Neutral Deployment Decision Guide

Different educational setups have different operational constraints. Choose the approach that matches your institution's scale and IT capabilities:

### Option A: Built-In LMS SEB Integration (No SEB Server Needed)
* **Best For:** Individual teachers, small schools, or departments using Moodle, OpenOlat, or Open edX that only need browser lockdown settings per quiz.
* **Why:** Modern LMS platforms natively generate `.seb` configuration files and verify browser keys without running any extra server infrastructure.
* **Trade-Off:** No live proctor dashboard, no live screen proctoring screenshots, and no remote quit/lock commands.

### Option A: Standard `[seb-server-setup](https://github.com/SafeExamBrowser/seb-server-setup)` Docker Compose
* **Best For:** Universities and colleges with Linux/Docker system administrators who already manage reverse proxies, backups, and upgrades via Git and Docker Compose.
* **Why:** Minimal moving parts, direct upstream alignment, and straightforward upgrades by pulling updated `.env` / `docker-compose.yml` templates.
* **Trade-Off:** Requires command-line familiarity during initial setup and manual post-install REST/UI configuration.

### Option B: This [Turnkey]([https://github.com/SafeExamBrowser/seb-server-setup) Setup Wizard & VM Appliance
* **Best For:**
  * High schools, vocational schools, or exam labs importing a pre-built VMware `.ova` or Proxmox `.qcow2` appliance into an isolated or air-gapped network.
  * Managed hosting teams or QA engineers spinning up repeatable SEB Server instances automatically in CI/CD pipelines.
* **Why:** Eliminates manual `.env` editing, pre-caches Docker images for offline deployment, displays the appliance IP directly on the VM console (`/etc/issue`), and disables the setup wizard automatically after provisioning.
* **Trade-Off:** Ongoing maintenance (OS patching, database backups, and major SEB Server upgrades) still requires basic VM/Docker administration.

---

## 3. Repository Structure

```text
.
├── .github/
│   └── workflows/
│       ├── build-appliance.yml       # CI linting, Go/Node builds, and Packer validation
│       └── moodle-regression.yml     # E2E Moodle + headless SEB Server regression workflow
├── bootstrap/
│   └── post_boot_bootstrap.py        # Zero-dependency OAuth2 Institution & LMS API provisioner
├── ci/
│   ├── docker-compose.test.yml       # Ephemeral MariaDB + Moodle + Headless Wizard stack
│   ├── seed-moodle.sh                # Non-interactive Moodle CLI installer & REST token generator
│   └── mock_seb_client.py            # Mock SEB client + concurrent exam-spike load-test runner
├── go-installer/
│   ├── go.mod
│   └── main.go                       # Single-binary Go web & REST setup wizard
├── nodejs-installer/
│   ├── package.json
│   └── server.js                     # Express web & REST setup wizard
├── packer/
│   ├── build-ova.pkr.hcl             # Ubuntu 24.04 LTS Packer template (.ova & .qcow2) with image pre-pull
│   ├── cloud-init/
│   │   ├── meta-data
│   │   └── user-data                 # Autoinstall configuration
│   └── scripts/
│       └── update-seb-issue.sh       # Dynamic /etc/issue VM console IP & status banner
├── python-installer/
│   ├── app.py                        # FastAPI + Uvicorn web & REST setup wizard
│   └── requirements.txt
├── reverse-proxy/
│   ├── caddy/
│   │   └── Caddyfile                 # Automatic HTTPS reverse proxy for SEB Server 3.0
│   └── nginx/
│       └── nginx.conf                # Nginx reverse proxy with 3600s WebSocket timeouts
├── systemd/
│   ├── seb-firstboot-wizard.service  # Self-disabling first-boot setup service
│   └── seb-issue-banner.service      # Boot-time console banner updater
├── ui/
│   ├── index.html                    # Offline-ready Bootstrap 5 Light 4-step wizard UI
│   └── vendor/
│       ├── bootstrap.min.css         # Local offline Bootstrap CSS bundle
│       └── bootstrap.bundle.min.js   # Local offline Bootstrap JS bundle
├── LICENSE                           # GNU General Public License v3.0
└── README.md
```

---

## 4. Quick Start: Running the Setup Wizard & Appliance

### A. Standalone Setup Wizard (Go, Python, or Node.js)

Clone `seb-server-setup` to `/opt/seb-server-setup`, then start any of the three equivalent installer backends:

```bash
# 1. Go Single-Binary Installer
cd go-installer && go build -o seb-wizard main.go
sudo SEB_SETUP_DIR=/opt/seb-server-setup ./seb-wizard

# 2. Python FastAPI Installer
cd python-installer && pip install -r requirements.txt
sudo SEB_SETUP_DIR=/opt/seb-server-setup uvicorn app:app --host 0.0.0.0 --port 8088

# 3. Node.js Express Installer
cd nodejs-installer && npm install
sudo SEB_SETUP_DIR=/opt/seb-server-setup node server.js
```

Open `http://<SERVER_IP>:8088` in a browser to complete the 4-step wizard (School & Admin, Domain & HTTPS, Features & LMS, One-Click Deploy).

### B. Building the Offline Turnkey VM Image (Packer)

The Packer template builds an Ubuntu 24.04 LTS appliance with Docker, the compiled Go wizard, `systemd` first-boot units, `/etc/issue` IP banner, and pre-pulled SEB Server 3.0 Docker images for air-gapped school deployment:

```bash
cd packer
packer init build-ova.pkr.hcl
packer build -var="prepull_sps_image=true" build-ova.pkr.hcl
```

On first VM boot, the console displays `http://<APPLIANCE_IP>:8088`. Once setup completes, `seb-firstboot-wizard.service` runs `bootstrap/post_boot_bootstrap.py` and disables itself permanently.

---

## 5. Automated & Regression Testing with Moodle (CI/CD Usage)

This suite also acts as a headless test harness for automated end-to-end (E2E) and performance regression pipelines with Moodle, OpenOlat, or Open edX.

### End-to-End CI Pipeline Flow

1. **Start Moodle & Headless Wizard (`ci/docker-compose.test.yml`):** Launches containerized MariaDB, Moodle (`moodlehq/moodle-php-apache:8.3`), and the Go wizard on port `8088`.
2. **Seed Moodle REST Token (`ci/seed-moodle.sh`):** Installs Moodle via CLI, enables REST webservices, and prints a permanent API token.
3. **Trigger Headless SEB Server Deployment (`POST /api/deploy`):**
   ```bash
   curl -fsS -X POST http://localhost:8088/api/deploy      -H "Content-Type: application/json"      -d '{
       "institutionName": "CI Regression University",
       "adminPassword": "CiAdminPass2026!",
       "autoGenerateSecrets": true,
       "domain": "localhost",
       "httpsMode": "internal",
       "enableSps": false,
       "offlinePullNever": false,
       "lmsType": "MOODLE",
       "lmsUrl": "http://moodle",
       "lmsToken": "'"${MOODLE_TOKEN}"'"
     }'
   ```
4. **Provision Institution & LMS Connection (`bootstrap/post_boot_bootstrap.py`):** Polls SEB Server until Spring Boot is healthy, authenticates via `/oauth/token`, configures the Institution, and activates the Moodle Assessment Tool Setup.
5. **Run Mock SEB Client Regression & Exam-Spike Load Tests (`ci/mock_seb_client.py`):**

   * **Single-Client Functional & Remote Quit Assertion:**
     ```bash
     python3 ci/mock_seb_client.py        --base-url http://localhost:8080        --exam-id 1        --student-id ci-student-001        --pings 3        --test-proctor-quit        --admin-password "CiAdminPass2026!"
     ```
   * **Concurrent Exam-Start Spike Load Test (`--concurrent-students`):** Simulates `N` students connecting simultaneously over a staggered `--ramp-up` window, outputs JSON `avg`/`p50`/`p95`/`p99`/`max` latencies for handshakes and pings, and enforces a CI SLA threshold (`--max-p95-handshake-ms`):
     ```bash
     python3 ci/mock_seb_client.py        --base-url http://localhost:8080        --exam-id 1        --concurrent-students 50        --ramp-up 3.0        --pings 5        --interval 1.0        --max-p95-handshake-ms 1500
     ```

### CI Caveats
* **Mocking vs. Desktop SEB:** Real Safe Exam Browser desktop clients block automated UI drivers by design. Use `ci/mock_seb_client.py` to test `/exam-api/v1/handshake`, `/exam-api/v1/event`, `/exam-api/v1/ping`, and `SEB_QUIT` flows in CI.
* **Startup Timeouts:** Allow `120–180s` for initial Java Spring Boot + MariaDB schema initialization in CI runners.

---

## 6. License & Copyright

Copyright © 2026 **ETH Zurich**  
Author: **[Nexterday](https://github.com/Nexterday)**

This program is free software: you can redistribute it and/or modify it under the terms of the **GNU General Public License v3.0 (GPL-3.0)** as published by the Free Software Foundation. See `LICENSE` for full terms.
