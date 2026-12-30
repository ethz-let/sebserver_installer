"""Tests for bootstrap/deploy.py. Run with: python3 -m unittest discover -s tests"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bootstrap"))
import deploy  # noqa: E402

OFFICIAL_ENV = "# comment\nSEBSERVER_PWD=somePW\nDB_SA_PWD=somePW\nDB_VOLUME_NAME=seb-server-mariadb\n" \
               "DNS_NAME=localhost\nSEBSERVER_VERSION=v3.0-stable"


def form(**changes):
    data = {"instName": "Test School", "adminUser": "sebserver-admin", "adminPwd": "Long-Enough-2026",
            "domainName": "seb.example.org", "tlsMode": "letsencrypt", "enableSps": False, "lmsType": "NONE"}
    data.update(changes)
    return data


class FormTest(unittest.TestCase):
    def test_valid(self):
        self.assertEqual("seb.example.org", deploy.check_form(form())["domain"])
        self.assertEqual("10.0.0.5", deploy.check_form(form(domainName="10.0.0.5", tlsMode="internal"))["domain"])

    def test_refused(self):
        for bad in ({"domainName": "a.ch\nSEBSERVER_VERSION=evil"}, {"domainName": "a.ch }"}, {"domainName": "10.0.0.999"},
                    {"domainName": ""}, {"domainName": "10.0.0.5"}, {"domainName": "-a.ch"}, {"instName": ""},
                    {"instName": "a\nb c"}, {"adminUser": "a b c"}, {"adminPwd": "short"}, {"adminPwd": None},
                    {"tlsMode": "none"}, {"enableSps": "yes"}, {"institutionName": "x"}, {"lmsType": "ANS"},
                    {"lmsType": "MOODLE", "lmsUrl": "file:///etc/passwd", "lmsToken": "t"},
                    {"lmsType": "MOODLE", "lmsUrl": "https://m.example.org"},
                    {"lmsType": "OPEN_OLAT", "lmsUrl": "https://o.example.org", "lmsToken": "t"}):
            with self.subTest(bad), self.assertRaises(deploy.SetupError):
                deploy.check_form(form(**bad))


class DeployTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "setup"
        self.folder = self.root / "docker/prod/bundled"
        self.folder.mkdir(parents=True)
        (self.folder / "docker-compose.yml").touch()
        (self.folder / ".env").write_text(OFFICIAL_ENV, encoding="utf-8")
        self.stamp = Path(temp.name) / "state" / "stamp"
        env = {"SEB_SETUP_DIR": str(self.root), "STAMP_FILE": str(self.stamp)}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.volume_exists = False
        self.up_works = True

    def fake_run(self, cmd, cwd=None, env=None):
        if "volume" in cmd:
            return subprocess.CompletedProcess(cmd, 0 if self.volume_exists else 1, "", "")
        if "up" in cmd:
            return subprocess.CompletedProcess(cmd, 0 if self.up_works else 1, "", "no space left")
        return subprocess.CompletedProcess(cmd, 0, "seb-webservice\n", "")

    def deploy(self, **changes):
        with mock.patch.object(deploy, "run", self.fake_run):
            return deploy.deploy(form(**changes))

    def test_keeps_the_official_values(self):
        self.deploy()
        env = deploy.read_env(self.folder / ".env")
        self.assertEqual("v3.0-stable", env["SEBSERVER_VERSION"])
        self.assertEqual("seb-server-mariadb", env["DB_VOLUME_NAME"])
        self.assertEqual("seb.example.org", env["DNS_NAME"])
        self.assertRegex(env["DB_SA_PWD"], "^[0-9a-f]{32}$")
        self.assertNotEqual(env["DB_SA_PWD"], env["SEBSERVER_PWD"])
        for name in (self.folder / ".env", self.folder / "docker-compose.override.yml", deploy.bootstrap_file()):
            self.assertEqual(0o600, name.stat().st_mode & 0o777)

    def test_failure_can_be_repeated_with_the_same_secrets(self):
        self.up_works = False
        with self.assertRaisesRegex(deploy.SetupError, "no space left"):
            self.deploy()
        self.assertFalse(self.stamp.exists())
        before = deploy.read_env(self.folder / ".env")
        self.up_works = self.volume_exists = True
        self.deploy()
        self.assertEqual(before, deploy.read_env(self.folder / ".env"))

    def test_second_setup_is_refused(self):
        self.deploy()
        before = (self.folder / ".env").read_text()
        with self.assertRaisesRegex(deploy.SetupError, "complete already"):
            self.deploy(adminUser="attacker")
        self.assertEqual(before, (self.folder / ".env").read_text())

    def test_unknown_database_is_refused(self):
        self.volume_exists = True
        with self.assertRaisesRegex(deploy.SetupError, "database already"):
            self.deploy()

    def test_missing_compose_file_is_an_error(self):
        (self.folder / "docker-compose.yml").unlink()
        with self.assertRaisesRegex(deploy.SetupError, "No docker-compose.yml"):
            self.deploy()

    def test_special_characters_reach_the_container_unchanged(self):
        pwd = "p$ss#1 \"x\" ${HOME} \\ ä"
        line = next(x for x in deploy.override_yaml("A & \"B\"", "adm", False, pwd).splitlines() if "init_pwd" in x)
        self.assertEqual(pwd, json.loads(line.split(": ", 1)[1].replace("$$", "$")))
        self.assertNotIn("init_pwd", deploy.override_yaml("A", "adm", False, None))

    def test_https_file(self):
        caddy = self.root / "Caddyfile"
        caddy.write_text("original", encoding="utf-8")
        with mock.patch.dict(os.environ, {"WIZARD_CADDYFILE": str(caddy)}):
            self.assertIn("https://10.0.0.5", self.deploy(domainName="10.0.0.5", tlsMode="internal"))
        self.assertIn("tls internal", caddy.read_text())
        self.assertIn("default_sni 10.0.0.5", caddy.read_text())
        self.assertEqual("original", (self.root / "Caddyfile.before-seb").read_text())


class CommandTest(unittest.TestCase):
    def test_answers_are_json(self):
        script = Path(deploy.__file__)
        for data in ("", "[]", "{}", '{"lmsType": "ANS"}'):
            out = subprocess.run([sys.executable, str(script), "test-lms"], input=data, capture_output=True, text=True,
                                 check=True).stdout
            self.assertEqual(data == "{}", json.loads(out)["ok"])


if __name__ == "__main__":
    unittest.main()
