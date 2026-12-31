# Test plan

Tester: ____  Date: ____  Commit: ____  SEB Server: ____  Browser: ____  Server: ____

## Setup

- Clean Ubuntu 24.04 server or VM, 4 CPU cores, 8 GB memory, 25 GB disk, amd64, with internet access. Take a snapshot, because most cases start from the clean state.
- Install with `sudo bash packer/scripts/provision.sh "$PWD"` from a copy of this repository, then `sudo systemctl start seb-firstboot-wizard`.
- Setup code: `sudo cat /run/seb-server-wizard/setup-code`.
- Moodle: step 1 in [ci-testing.md](ci-testing.md#steps). Create a course and a quiz that is open today.

### Test data

| Item | Value |
| :--- | :--- |
| Institution | `Test & "School" $HOME` |
| Administrator | `schooladmin`, second account `schooladmin-exams` |
| Password | your own, 12 characters or more, with a space and the characters `$` and `#` |
| Address | IP address of the server, certificate "internal" |
| Course and quiz | `Biology A & B` (short name `BIO1`), quiz `Exam "Cells" 1` |

## Automatic tests

```bash
python3 -m unittest discover -s tests -v
python3 -m unittest tests.test_deploy -k database  # only tests with "database" in the name
```

A pass ends with `OK`. The static checks are listed in `CONTRIBUTING.md` and run in the workflow `build-appliance.yml`.

## Smoke test (about 15 minutes)

- [ ] TP-01 The console shows the address of the wizard and a setup code.
- [ ] TP-02 The page opens. The browser loads files from this server only.
- [ ] TP-03 "Next" does not go on while a required field is empty.
- [ ] TP-04 "Test Connection" with the right Moodle token names the site.
- [ ] TP-05 "Launch" ends with a green message with the address and both account names.
- [ ] TP-06 `docker ps` lists five running containers.
- [ ] TP-07 `journalctl -u seb-bootstrap` ends with "SEB Server is ready."
- [ ] TP-08 `https://<address>` shows the login page, `http://` forwards to it.
- [ ] TP-09 Both accounts can log in.
- [ ] TP-10 The LMS connection is active, and the quiz is listed.
- [ ] TP-11 Port 8088 is closed. Port 8080 cannot be reached from another computer.
- [ ] TP-12 After a restart of the machine, SEB Server is back and the wizard is not.

## Wizard page

- [ ] TP-20 **Phone.** Open the page at 390 pixels width and go through all steps. Nothing is cut off, no sideways scrolling.
- [ ] TP-21 **LMS fields.** Moodle asks for a token. OpenOlat, Open edX and ANS ask for user and secret. "Standalone" asks for nothing.
- [ ] TP-22 **Wrong token.** Message: Moodle refuses the token.
- [ ] TP-23 **Moodle without `quizaccess_sebserver`.** Choose the type with plugin. The message names the missing plugin.
- [ ] TP-24 **LMS address that does not exist, or answers with 404.** An error, not "connected".
- [ ] TP-25 **Special characters.** Use the test data above. After the setup, the institution has exactly this name and the password works.

## Refused access

Replace `$U` with the address of the wizard. After each case the wizard still runs and `docker ps` is empty.

- [ ] TP-30 `curl -X POST $U/api/deploy -d '{}'` without a code: 401. The same with a wrong code.
- [ ] TP-31 The same for `/api/test-lms`.
- [ ] TP-32 A page of another site cannot send the request: an `OPTIONS` request gets no `Access-Control-Allow-Origin`.
- [ ] TP-33 A body of more than 64 KB: 413.
- [ ] TP-34 A line break in `domainName`, an unknown field, or a password of 11 characters: `"ok": false` with the reason.
- [ ] TP-35 Two requests at the same time: one is accepted, the other gets "A setup is running already."
- [ ] TP-36 After the setup, `systemctl start seb-firstboot-wizard` does not open the wizard again. Starting the Go, Python or Node.js version by hand ends at once with a message.

## After the setup

- [ ] TP-40 **Passwords.** Search `/opt/seb-server-setup`, `/var/lib/seb-server`, the journal, `docker inspect` and `docker logs` for the password and the LMS token. No match.
- [ ] TP-41 **File rights.** `.env` and `docker-compose.override.yml` have mode 600.
- [ ] TP-42 **Official settings.** Compare `.env` with the original (`git diff` in `/opt/seb-server-setup`). Only the host name and the placeholder passwords differ.
- [ ] TP-43 **Accounts.** `schooladmin` is server administrator. `schooladmin-exams` has the roles for institution, exams and support.
- [ ] TP-44 **SSH on the VM image.** Password login is refused. New host keys are created at the first start.

## Failures

- [ ] TP-50 **Start fails.** Stop Docker's access to the registry and use a server without the images. The wizard shows the error of Docker. Allow access again and repeat: it works, with the same generated passwords.
- [ ] TP-51 **Old database.** Remove `.env`, the override file and the stamp file, restore the original `.env`, keep the volume. The wizard refuses and names the volume.
- [ ] TP-52 **LMS not reachable from SEB Server.** The setup finishes. The journal says that the LMS has to be added in SEB Server.
- [ ] TP-53 **Repeat.** `systemctl restart seb-bootstrap` after success changes nothing.

## Python and Node.js version

- [ ] TP-60 Repeat TP-30, TP-33, TP-34, TP-36 and one successful setup with each version. The answers are the same as with the Go version.

## Real test with students

Exam from the Moodle quiz, client configuration for starting an exam, commands in [ci-testing.md](ci-testing.md#steps).

- [ ] TP-70 One simulated client: handshake, pings, and the quit command of the supervisor arrives.
- [ ] TP-71 50 clients in 3 seconds, 5 pings each: no failed client. On a server without emulation also note the response times.
- [ ] TP-72 The real Safe Exam Browser on Windows, macOS and iPad opens the quiz and appears in the monitoring.
- [ ] TP-73 Screen proctoring switched on: screenshots of the client arrive.
- [ ] TP-74 Build the VM image, import the `.ova` into VMware and the `.qcow2` into Proxmox, and do the smoke test without internet access.
- [ ] TP-75 Public host name with a certificate of Let's Encrypt.

## Measured figures

| Version | Server | Case | Result |
| :--- | :--- | :--- | :--- |
| Unreleased, 2026-12-30 | 4 cores, 8 GB, amd64 emulated on arm64 | TP-71 | 50 of 50 clients without an error. Handshake 4.9 s, ping 49 ms (median) |

The times come from an emulated processor and say nothing about a real server.

## Tracing a bug

| Where | What |
| :--- | :--- |
| `journalctl -u seb-firstboot-wizard` | Wizard, setup code, errors at the start |
| `journalctl -u seb-bootstrap` | Accounts and LMS connection |
| `docker logs seb-webservice` | SEB Server. "Access denied" means that `.env` and database volume do not belong together |
| `caddy validate --config /etc/caddy/Caddyfile`, `journalctl -u caddy` | HTTPS |

A report needs: commit, version of the wizard, operating system, the message shown, and the journal without passwords.
