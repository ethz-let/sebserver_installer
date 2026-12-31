# Reference

Settings, messages and files of the setup wizard. The installation itself is described in the [README](../README.md).

## Settings of the wizard

The settings are environment variables.

| Variable | Default | Meaning |
| :--- | :--- | :--- |
| `SEB_SETUP_DIR` | `/opt/seb-server-setup` | Folder of the official setup |
| `STAMP_FILE` | `/var/lib/seb-server/.wizard-completed` | Written after success. While it exists, the wizard refuses to start |
| `WIZARD_HOST`, `WIZARD_PORT` | `127.0.0.1`, `8088` | Address of the wizard |
| `WIZARD_SETUP_CODE` | random | Fixed setup code, for automatic installations |
| `SETUP_CODE_FILE` | not set | File that receives the setup code |
| `WIZARD_CADDYFILE` | not set | Caddy configuration to write |
| `EXIT_ON_DEPLOY` | `0` | `1` ends the wizard after success |

## When something fails

- The wizard shows the error and can be used again. Generated secrets are kept.
- "There is a database already": the volume belongs to an earlier installation. Restore its `.env`, or remove the volume if the data is not needed.
- Step after the wizard: `journalctl -u seb-bootstrap`, then `sudo systemctl restart seb-bootstrap`.
- SEB Server itself: `docker logs seb-webservice`.

## Official setup and wizard compared

| Task | Official `seb-server-setup` | With this repository |
| :--- | :--- | :--- |
| First configuration | Edit the `.env` file over SSH | Page with four steps, or `POST /api/deploy` for scripts |
| Passwords of the database and the services | Choose `SEBSERVER_PWD` and `DB_SA_PWD` by hand | Random, written to `.env` with mode 600. The other settings of the official `.env` are kept |
| First login | Look up the password with `docker logs` | Name and password are chosen on the page |
| Account for exams and connection to the LMS | Enter by hand in SEB Server | `post_boot_bootstrap.py` creates the account, then registers, tests and activates the connection (Moodle, OpenOlat, Open edX or ANS). Afterwards it removes the setup passwords |
| HTTPS | Configure a reverse proxy, including long timeouts for WebSockets | Written for Caddy on the fresh server; examples for Caddy and nginx otherwise |
| Without internet access | Not provided for | The page loads no external files. The VM image contains the container images (not tested yet) |
| First start of a machine | Start by hand with `docker compose` | systemd unit `seb-firstboot-wizard.service`, which switches itself off. The console shows the address |
| Automatic tests | Set up by hand | Moodle for tests, a GitHub Actions workflow and simulated students, see [ci-testing.md](ci-testing.md) |

What the official setup does better: it has fewer parts, stays directly in line with SEB Server, and is upgraded by taking over the new
`.env` and `docker-compose.yml` files.

## Files of the repository

```text
.github/workflows/build-appliance.yml   Lint, unit tests, builds and template checks
bootstrap/deploy.py                     Checks the input, writes the configuration, starts SEB Server
bootstrap/post_boot_bootstrap.py        Second account, LMS connection, removal of the setup passwords
ci/docker-compose.test.yml              Moodle with MariaDB for tests
ci/seed-moodle.sh                       Installs that Moodle and prints a web service token
ci/mock_seb_client.py                   Simulated SEB client and load test
docs/ci-testing.md                      Tests with Moodle and simulated students
docs/reference.md                       This page
docs/TEST_PLAN.md                       Test cases and test data
go-installer/  nodejs-installer/  python-installer/
                                        Three versions of the wizard. All of them call bootstrap/deploy.py
packer/                                 Template and scripts for the VM image (.ova and .qcow2)
reverse-proxy/                          Examples for Caddy and nginx
systemd/                                Units for the wizard and the step after it
tests/test_deploy.py                    Unit tests
ui/                                     Page of the wizard, no external files
```
