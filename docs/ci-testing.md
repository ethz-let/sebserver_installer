# Tests with Moodle and simulated students

The repository can install SEB Server without the page, connect it to a Moodle made for tests, and send simulated students into an exam.
This is meant for automatic tests on every change (CI) and for load tests. The simulated client speaks the protocol of SEB Server. It is
not Safe Exam Browser and shows no quiz.

The steps were carried out with Moodle. OpenOlat, Open edX and ANS can be connected as well, but were not tested.

## Steps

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

## Good to know

- **Simulated and real SEB.** The real Safe Exam Browser blocks tools that control a program from outside, by design. `ci/mock_seb_client.py`
  therefore calls the interface of SEB Server directly: `/exam-api/v1/handshake`, `/exam-api/v1/seblog`, `/exam-api/v1/sebping`, and the
  quit command of the supervisor (`SEB_QUIT`).
- **Start-up time.** Allow 120 to 180 seconds for the first start of SEB Server and its database.
