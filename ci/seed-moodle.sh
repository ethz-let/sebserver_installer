#!/usr/bin/env bash
# Seed a test Moodle course, quiz, and REST Webservice token for SEB Server CI
# Author: Nexterday (https://github.com/Nexterday)
# Copyright (c) 2026 ETH Zurich
# License: GNU General Public License v3.0 (GPL-3.0)

set -euo pipefail

MOODLE_DIR="/var/www/html"
TOKEN_OUT="/tmp/moodle_seb_token.txt"

if [ ! -f "${MOODLE_DIR}/config.php" ]; then
  php "${MOODLE_DIR}/admin/cli/install.php" \
    --non-interactive \
    --agree-license \
    --wwwroot="http://moodle" \
    --dataroot="/var/www/moodledata" \
    --dbtype="mariadb" \
    --dbhost="moodle-db" \
    --dbname="moodle" \
    --dbuser="moodle" \
    --dbpass="moodle_test_pwd" \
    --fullname="ETH SEB Regression Moodle" \
    --shortname="SEBTest" \
    --adminuser="admin" \
    --adminpass="Admin123!" \
    --adminemail="seb-ci@example.org"
fi

# shellcheck disable=SC2016
php -r '
define("CLI_SCRIPT", true);
require("/var/www/html/config.php");
require_once($CFG->libdir . "/clilib.php");

set_config("enablewebservices", 1);
set_config("webserviceprotocols", "rest");
set_config("enablemobilewebservice", 1);

$admin = get_admin();
$service = $DB->get_record("external_services", ["shortname" => "moodle_mobile_app"]);
if (!$service) {
    $service = $DB->get_record_sql("SELECT * FROM {external_services} ORDER BY id ASC LIMIT 1");
}

$DB->set_field("external_services", "enabled", 1, ["id" => $service->id]);

$existing = $DB->get_record("external_tokens", ["userid" => $admin->id, "externalserviceid" => $service->id]);
if ($existing) {
    $token = $existing->token;
} else {
    $token = \core_external\util::generate_token(EXTERNAL_TOKEN_PERMANENT, $service, $admin->id, context_system::instance());
}
file_put_contents("/tmp/moodle_seb_token.txt", trim($token));
echo "Moodle REST Token provisioned successfully.\n";
'

# The script runs as root, the web server does not.
chown www-data "${MOODLE_DIR}/config.php"
chown -R www-data /var/www/moodledata

cat "${TOKEN_OUT}"
