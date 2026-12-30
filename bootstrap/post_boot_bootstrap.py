#!/usr/bin/env python3
"""
SEB Server 3.0 post-boot setup.

Waits for SEB Server, creates the account that manages the exams, connects the LMS and then
removes the admin password and the LMS secrets from the files of the setup. Can be repeated
after a failure.

Author: Nexterday (https://github.com/Nexterday)
Copyright (c) 2026 ETH Zurich
License: GNU General Public License v3.0 (GPL-3.0)
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import deploy  # noqa: E402

BASE_URL = os.environ.get("SEB_BASE_URL", "http://127.0.0.1:8080/seb-web").rstrip("/")
API = "/admin-api/v1"
EXAM_ROLES = ["INSTITUTIONAL_ADMIN", "EXAM_ADMIN", "EXAM_SUPPORTER"]
FORM = "application/x-www-form-urlencoded"


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def request(method: str, path: str, auth: str, body: bytes | None = None, ctype: str = FORM):
    headers = {"Authorization": auth, "Accept": "application/json", "Content-Type": ctype}
    req = urllib.request.Request(BASE_URL + path, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else None
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        raise ApiError(exc.code, f"HTTP {exc.code} on {method} {path}: {detail}") from exc


def login(secret: str, user: str, pwd: str) -> str:
    basic = base64.b64encode(f"guiClient:{secret}".encode()).decode()
    data = urllib.parse.urlencode(
        {"grant_type": "password", "username": user, "password": pwd, "scope": "read write"}).encode()
    return "Bearer " + request("POST", "/oauth/token", f"Basic {basic}", data)["access_token"]


def wait_and_login(secret: str, user: str, pwd: str, max_wait: int) -> str:
    """The service answers before the first account exists, so a refused login is repeated too."""
    deadline = time.monotonic() + max_wait
    last = "no answer"
    while time.monotonic() < deadline:
        try:
            return login(secret, user, pwd)
        except (ApiError, OSError, ValueError, KeyError, TypeError) as exc:
            last = str(exc)
        time.sleep(5)
    raise RuntimeError(f"No login within {max_wait} s. Last answer: {last}")


def exam_account(auth: str, secret: str, user: str, pwd: str) -> str:
    """SEB Server does not let the server administrator manage exams or LMS connections.
    A second account of the same institution gets these rights. Returns its login."""
    try:
        return login(secret, user, pwd)
    except ApiError as exc:
        if exc.status not in (400, 401):
            raise
    institution = request("GET", f"{API}/useraccount/me", auth)["institutionId"]
    fields = [("institutionId", institution), ("name", user), ("surname", user), ("username", user),
              ("language", "en"), ("timezone", "UTC"), ("newPassword", pwd), ("confirmNewPassword", pwd)]
    fields += [("userRoles", role) for role in EXAM_ROLES]
    account = request("POST", f"{API}/useraccount", auth, urllib.parse.urlencode(fields).encode())
    if not account.get("active"):
        request("POST", f"{API}/useraccount/{account['uuid']}/active", auth)
    return wait_and_login(secret, user, pwd, 60)


def connect_lms(auth: str, lms: dict) -> str:
    name = f"{lms['type']} Primary"
    page = request("GET", f"{API}/lms-setup?page_size=100", auth)
    entry = next((i for i in page["content"] if i["name"] == name), None)
    if not entry:
        institution = request("GET", f"{API}/useraccount/me", auth)["institutionId"]
        fields = {"institutionId": institution, "name": name, "lmsType": lms["type"], "lmsUrl": lms["url"]}
        for key, field in (("token", "lmsRestApiToken"), ("user", "lmsClientname"), ("secret", "lmsClientsecret")):
            if lms.get(key):
                fields[field] = lms[key]
        entry = request("POST", f"{API}/lms-setup", auth, urllib.parse.urlencode(fields).encode())
    result = request("GET", f"{API}/lms-setup/test/{entry['id']}", auth)
    problems = result.get("errors") or result.get("missingLMSSetupAttribute")
    if problems:
        return f"'{name}' is saved but not active, SEB Server reports: {json.dumps(problems)[:500]}"
    if not entry.get("active"):
        request("POST", f"{API}/lms-setup/{entry['id']}/active", auth)
    return f"'{name}' is connected and active."


def remove_secrets(cfg: dict) -> None:
    folder = Path(cfg["composeDir"])
    deploy.write_private(folder / "docker-compose.override.yml",
                         deploy.override_yaml(cfg["institution"], cfg["adminUser"], cfg["enableSps"], None))
    # The container keeps its environment and its log until it is created again.
    proc = subprocess.run(["docker", "compose", "up", "-d"], cwd=folder, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"docker compose failed: {proc.stderr[-400:]}")


def main() -> int:
    state = deploy.bootstrap_file()
    if not state.exists():
        print("Nothing to do: the setup has run already.")
        return 0
    cfg = json.loads(state.read_text(encoding="utf-8"))
    secret = deploy.read_env(Path(cfg["composeDir"]) / ".env")["SEBSERVER_PWD"]
    user, pwd = cfg["adminUser"], cfg["adminPwd"]

    print(f"[1/4] Waiting for SEB Server at {BASE_URL} ...", flush=True)
    auth = wait_and_login(secret, user, pwd, 600)
    print(f"[2/4] Account '{deploy.exam_user(user)}' for exams and LMS ...", flush=True)
    auth = exam_account(auth, secret, deploy.exam_user(user), pwd)
    if cfg["lms"]["type"] == "NONE":
        print("[3/4] No LMS chosen.", flush=True)
    else:
        try:
            print(f"[3/4] {connect_lms(auth, cfg['lms'])}", flush=True)
        except (ApiError, OSError) as exc:
            print(f"[3/4] The LMS is not connected, please add it in SEB Server: {exc}", flush=True)
    print("[4/4] Removing the passwords of the setup and restarting SEB Server ...", flush=True)
    remove_secrets(cfg)
    wait_and_login(secret, user, pwd, 600)
    state.unlink()
    print("SEB Server is ready.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, ApiError, KeyError, OSError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
