#!/usr/bin/env python3
"""
SEB Server 3.0 setup: checks the wizard input, writes the configuration and starts the containers.

Used by the Go, Python and Node.js wizard. Reads the form as JSON from standard input and
prints one JSON object: {"ok": bool, "message": str}.

    deploy.py test-lms < form.json
    deploy.py deploy   < form.json

Author: Nexterday (https://github.com/Nexterday)
Copyright (c) 2026 ETH Zurich
License: GNU General Public License v3.0 (GPL-3.0)
"""

from __future__ import annotations

import fcntl
import ipaddress
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

LMS_TYPES = ("NONE", "MOODLE", "MOODLE_PLUGIN", "OPEN_OLAT", "OPEN_EDX", "ANS_DELFT")
TOKEN_LMS = ("MOODLE", "MOODLE_PLUGIN")
PLUGIN_FUNCTION = "quizaccess_sebserver_get_exams"
PLACEHOLDER_SECRETS = ("", "somePW")
HOSTNAME = re.compile(r"^(?=.{1,253}$)[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*$")


class SetupError(Exception):
    """A problem the person in front of the wizard can read and act on."""


def setup_root() -> Path:
    return Path(os.environ.get("SEB_SETUP_DIR") or "/opt/seb-server-setup")


def stamp_file() -> Path:
    return Path(os.environ.get("STAMP_FILE") or "/var/lib/seb-server/.wizard-completed")


def bootstrap_file() -> Path:
    return stamp_file().parent / "bootstrap.json"


def compose_dir() -> Path:
    """The bundled production setup, or SEB_SETUP_DIR itself if it holds a compose file."""
    root = setup_root()
    for candidate in (root, root / "docker" / "prod" / "bundled"):
        if (candidate / "docker-compose.yml").is_file():
            return candidate
    raise SetupError(f"No docker-compose.yml found below {root}. Clone seb-server-setup to this folder first.")


def exam_user(admin: str) -> str:
    """The server administrator may not manage exams, so there is a second account for it."""
    return f"{admin}-exams"


def is_ip(value: str) -> bool:
    try:
        ipaddress.IPv4Address(value)
        return True
    except ValueError:
        return False


def text(form: dict, key: str) -> str:
    value = form.get(key, "")
    if not isinstance(value, str):
        raise SetupError(f"{key} must be a text.")
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise SetupError(f"{key} contains line breaks or control characters.")
    return value


def check_lms(form: dict) -> dict:
    lms = {
        "type": text(form, "lmsType").strip() or "NONE",
        "url": text(form, "lmsUrl").strip().rstrip("/"),
        "token": text(form, "lmsToken").strip(),
        "user": text(form, "lmsUser").strip(),
        "secret": text(form, "lmsSecret"),
    }
    if lms["type"] not in LMS_TYPES:
        raise SetupError(f"Unknown LMS type. Allowed: {', '.join(LMS_TYPES)}.")
    if lms["type"] == "NONE":
        return {"type": "NONE"}
    parts = urllib.parse.urlsplit(lms["url"])
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.query or parts.fragment:
        raise SetupError("The LMS URL must look like https://moodle.example.org.")
    if lms["type"] in TOKEN_LMS and not lms["token"]:
        raise SetupError("Moodle needs an API token.")
    if lms["type"] not in TOKEN_LMS and not (lms["user"] and lms["secret"]):
        raise SetupError("This LMS needs an API user name and its secret.")
    return lms


def check_form(form: dict) -> dict:
    known = {"instName", "adminUser", "adminPwd", "domainName", "tlsMode", "enableSps",
             "lmsType", "lmsUrl", "lmsToken", "lmsUser", "lmsSecret"}
    unknown = sorted(set(form) - known)
    if unknown:
        raise SetupError(f"Unknown fields: {', '.join(unknown)}.")
    cfg = {
        "inst": text(form, "instName").strip(),
        "user": text(form, "adminUser").strip(),
        "pwd": text(form, "adminPwd"),
        "domain": text(form, "domainName").strip().lower(),
        "tls": text(form, "tlsMode"),
        "sps": form.get("enableSps", False),
        "lms": check_lms(form),
    }
    if not 3 <= len(cfg["inst"]) <= 255:
        raise SetupError("The institution name needs 3 to 255 characters.")
    if not re.fullmatch(r"[A-Za-z0-9._@-]{3,60}", cfg["user"]):
        raise SetupError("The admin user name needs 3 to 60 characters: letters, digits and . _ @ -")
    if not 12 <= len(cfg["pwd"]) <= 255:
        raise SetupError("The admin password needs 12 to 255 characters.")
    if cfg["tls"] not in ("letsencrypt", "internal"):
        raise SetupError("tlsMode must be letsencrypt or internal.")
    if not isinstance(cfg["sps"], bool):
        raise SetupError("enableSps must be true or false.")
    if not is_ip(cfg["domain"]) and (re.fullmatch(r"[0-9.]+", cfg["domain"]) or not HOSTNAME.match(cfg["domain"])):
        raise SetupError("Domain must be a host name such as seb.example.org or an IPv4 address.")
    if cfg["tls"] == "letsencrypt" and (is_ip(cfg["domain"]) or "." not in cfg["domain"]):
        raise SetupError("Let's Encrypt needs a public host name. Choose the internal certificate for an IP address.")
    return cfg


def test_lms(form: dict) -> str:
    lms = check_lms(form)
    if lms["type"] == "NONE":
        return "Standalone mode selected."
    if lms["type"] not in TOKEN_LMS:
        try:
            with urllib.request.urlopen(lms["url"], timeout=8) as resp:
                return f"The server answers (HTTP {resp.status}). The login is checked during the setup."
        except urllib.error.HTTPError as exc:
            raise SetupError(f"The server answers with HTTP {exc.code}. Check the address.") from exc
        except (OSError, ValueError) as exc:
            raise SetupError(f"Not reachable: {exc}") from exc
    data = urllib.parse.urlencode({
        "wstoken": lms["token"], "wsfunction": "core_webservice_get_site_info", "moodlewsrestformat": "json",
    }).encode()
    try:
        with urllib.request.urlopen(f"{lms['url']}/webservice/rest/server.php", data=data, timeout=8) as resp:
            info = json.loads(resp.read(2_000_000))
    except urllib.error.HTTPError as exc:
        raise SetupError(f"Moodle answers with HTTP {exc.code}. Check the address and that web services are on.") from exc
    except json.JSONDecodeError as exc:
        raise SetupError("The address answers, but not like a Moodle web service.") from exc
    except (OSError, ValueError) as exc:
        raise SetupError(f"Not reachable: {exc}") from exc
    if not isinstance(info, dict) or "sitename" not in info:
        reason = info.get("message", "unknown answer") if isinstance(info, dict) else "unknown answer"
        raise SetupError(f"Moodle refuses the token: {reason}")
    names = {f.get("name") for f in info.get("functions", [])}
    if lms["type"] == "MOODLE_PLUGIN" and PLUGIN_FUNCTION not in names:
        raise SetupError("The token works, but the service lacks the functions of the plugin quizaccess_sebserver. "
                         "Install the plugin or choose Moodle (Standard).")
    return f"Connected to {info['sitename']}. The token works."


def read_env(path: Path) -> dict:
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def write_private(path: Path, content: str, mode: int = 0o600) -> None:
    """Replace a file in one step, so an interrupted run never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".new")
    temp.unlink(missing_ok=True)
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(content)
    os.replace(temp, path)


def update_env(path: Path, changes: dict) -> None:
    """Change single values and keep everything else of the official file."""
    lines, left = [], dict(changes)
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        key = line.split("=", 1)[0].strip()
        lines.append(f"{key}={left.pop(key)}" if "=" in line and key in left else line)
    lines += [f"{key}={value}" for key, value in left.items()]
    write_private(path, "\n".join(lines) + "\n")


def yaml_value(value: str) -> str:
    """A JSON string is a valid YAML string. Compose would replace a single dollar sign."""
    return json.dumps(value).replace("$", "$$")


def override_yaml(inst: str, user: str, sps: bool, pwd: str | None) -> str:
    lines = [
        "# Written by the SEB Server setup wizard.",
        "services:",
        "  seb-webservice:",
        "    environment:",
        f"      sebserver_init_organisation_name: {yaml_value(inst)}",
        f"      sebserver_init_adminaccount_username: {yaml_value(user)}",
    ]
    if pwd is not None:
        lines.append(f"      sebserver_init_adminaccount_init_pwd: {yaml_value(pwd)}")
    lines += [
        f'      sebserver_feature_exam_seb_screenProctoring_enabled: "{str(sps).lower()}"',
        '      JAVA_HEAP_MAX: "3G"',
        "  sps-webservice:",
        "    environment:",
        f'      JAVA_HEAP_MIN: "{"1G" if sps else "256M"}"',
        f'      JAVA_HEAP_MAX: "{"2G" if sps else "512M"}"',
        "  reverse-proxy:",
        "    ports: !override",
        '      - "127.0.0.1:8080:8080"',
    ]
    return "\n".join(lines) + "\n"


def caddyfile(domain: str, tls: str) -> str:
    out = "# Written by the SEB Server setup wizard.\n"
    if is_ip(domain):
        out += f"{{\n    default_sni {domain}\n}}\n\n"
    out += f"{domain} {{\n"
    if tls == "internal":
        out += "    tls internal\n"
    return out + "    encode zstd gzip\n    reverse_proxy 127.0.0.1:8080\n}\n"


def run(cmd: list, cwd: Path | None = None, env: dict | None = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False,
                              env={**os.environ, **(env or {})})
    except FileNotFoundError as exc:
        raise SetupError(f"{cmd[0]} is not installed.") from exc


def last_lines(proc: subprocess.CompletedProcess) -> str:
    return "\n".join((proc.stderr or proc.stdout).strip().splitlines()[-6:])


def set_up_https(cfg: dict) -> bool:
    target = os.environ.get("WIZARD_CADDYFILE")
    if not target:
        return False
    path = Path(target)
    content = caddyfile(cfg["domain"], cfg["tls"])
    if path.exists() and "SEB Server setup wizard" not in path.read_text(encoding="utf-8"):
        shutil.copy2(path, path.with_name(path.name + ".before-seb"))
    write_private(path, content, 0o644)
    os.chmod(path, 0o644)
    with tempfile.TemporaryDirectory() as temp:  # The check creates a certificate authority.
        proc = run(["caddy", "validate", "--adapter", "caddyfile", "--config", str(path)],
                   env={"HOME": temp, "XDG_DATA_HOME": temp, "XDG_CONFIG_HOME": temp})
    if proc.returncode == 0:
        proc = run(["systemctl", "reload-or-restart", "caddy"])
    if proc.returncode != 0:
        raise SetupError(f"SEB Server runs, but HTTPS could not be set up:\n{last_lines(proc)}")
    return True


def deploy(form: dict) -> str:
    if stamp_file().exists():
        raise SetupError("The setup is complete already. The wizard makes no further changes.")
    cfg = check_form(form)
    folder = compose_dir()
    env_path = folder / ".env"
    env = read_env(env_path)

    changes = {"DNS_NAME": cfg["domain"]}
    fresh = env.get("DB_SA_PWD", "") in PLACEHOLDER_SECRETS
    if fresh:
        volume = env.get("DB_VOLUME_NAME", "")
        if volume and run(["docker", "volume", "inspect", volume]).returncode == 0:
            raise SetupError(f"There is a database already (volume {volume}), but its password is not in {env_path}. "
                             "Restore the old .env, or remove the volume if its data is not needed.")
    for key in ("SEBSERVER_PWD", "DB_SA_PWD"):
        if env.get(key, "") in PLACEHOLDER_SECRETS:
            changes[key] = secrets.token_hex(16)
    update_env(env_path, changes)
    write_private(folder / "docker-compose.override.yml",
                  override_yaml(cfg["inst"], cfg["user"], cfg["sps"], cfg["pwd"]))
    write_private(bootstrap_file(), json.dumps({
        "composeDir": str(folder), "institution": cfg["inst"], "adminUser": cfg["user"],
        "adminPwd": cfg["pwd"], "enableSps": cfg["sps"], "lms": cfg["lms"],
    }))

    proc = run(["docker", "compose", "up", "-d"], cwd=folder)
    if proc.returncode != 0:
        raise SetupError(f"docker compose failed:\n{last_lines(proc)}")
    services = run(["docker", "compose", "ps", "--services"], cwd=folder).stdout.split()
    if "seb-webservice" not in services:
        raise SetupError("docker compose reported no error, but SEB Server is not running.")
    https = set_up_https(cfg)

    write_private(stamp_file(), datetime.now(timezone.utc).isoformat() + "\n", 0o644)
    message = "SEB Server is starting. This takes a few minutes. "
    if https:
        message += f"Then open https://{cfg['domain']} and sign in as {cfg['user']}, or as "
        message += f"{exam_user(cfg['user'])} (same password) for exams and the LMS."
    else:
        message += "It listens on 127.0.0.1:8080 only. Set up HTTPS with one of the files in reverse-proxy/."
    if os.environ.get("EXIT_ON_DEPLOY") != "1":
        message += " Finish with: sudo python3 bootstrap/post_boot_bootstrap.py"
    return message


def main() -> int:
    action = {"test-lms": test_lms, "deploy": deploy}.get(sys.argv[1] if len(sys.argv) == 2 else "")
    if not action:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        form = json.load(sys.stdin)
        if not isinstance(form, dict):
            raise SetupError("Expected a JSON object.")
        if action is deploy:
            stamp_file().parent.mkdir(parents=True, exist_ok=True)
            with open(stamp_file().parent / ".deploy.lock", "w", encoding="utf-8") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError as exc:
                    raise SetupError("A setup is running already.") from exc
                message = deploy(form)
        else:
            message = test_lms(form)
        result = {"ok": True, "message": message}
    except json.JSONDecodeError:
        result = {"ok": False, "message": "The request is not valid JSON."}
    except SetupError as exc:
        result = {"ok": False, "message": str(exc)}
    except OSError as exc:
        result = {"ok": False, "message": f"Could not write or run: {exc}"}
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
