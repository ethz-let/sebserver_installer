#!/usr/bin/env python3
"""
SEB Server 3.0 Post-Boot REST API Bootstrap Script
Author: Nexterday (https://github.com/Nexterday)
Copyright (c) 2026 ETH Zurich
License: GNU General Public License v3.0 (GPL-3.0)
"""

import base64
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def load_env(env_path: str) -> dict:
    env = {}
    path = Path(env_path)
    if not path.exists():
        raise FileNotFoundError(f"Environment file not found: {env_path}")
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def http_request(url: str, method: str = "GET", headers: dict | None = None, data: bytes | None = None, timeout: int = 10):
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code} on {method} {url}: {err_body}") from e


def wait_for_seb_server(base_url: str, max_wait_sec: int = 300):
    print(f"[1/4] Waiting for SEB Server webservice at {base_url} ...")
    deadline = time.time() + max_wait_sec
    probe_urls = [f"{base_url}/actuator/health", f"{base_url}/admin-api/v1/info", f"{base_url}/oauth/token"]
    while time.time() < deadline:
        for url in probe_urls:
            try:
                req = urllib.request.Request(url, method="GET")
                with urllib.request.urlopen(req, timeout=5) as resp:
                    if resp.status < 500:
                        print("      -> SEB Server is responding.")
                        return
            except urllib.error.HTTPError as e:
                if e.code in (400, 401, 403, 405):
                    print("      -> SEB Server OAuth2 endpoint is up.")
                    return
            except Exception:
                pass
        time.sleep(5)
    raise TimeoutError(f"SEB Server did not become ready within {max_wait_sec}s.")


def get_oauth_token(base_url: str, client_id: str, client_secret: str, username: str, password: str) -> str:
    print(f"[2/4] Authenticating via OAuth2 password grant as '{username}' ...")
    token_url = f"{base_url}/oauth/token"
    basic_auth = base64.b64encode(f"{client_id}:{client_secret}".encode("utf-8")).decode("ascii")
    payload = urllib.parse.urlencode({
        "grant_type": "password",
        "username": username,
        "password": password,
        "scope": "read write",
    }).encode("utf-8")
    headers = {
        "Authorization": f"Basic {basic_auth}",
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json",
    }
    _, body = http_request(token_url, method="POST", headers=headers, data=payload)
    access_token = json.loads(body).get("access_token")
    if not access_token:
        raise RuntimeError(f"OAuth2 response missing access_token: {body}")
    print("      -> OAuth2 access token acquired.")
    return access_token


def create_or_update_institution(base_url: str, token: str, inst_name: str, url_suffix: str = "default") -> int:
    print(f"[3/4] Configuring Institution '{inst_name}' ...")
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"}
    _, list_body = http_request(f"{base_url}/admin-api/v1/institution?page_size=50", method="GET", headers=headers)
    data = json.loads(list_body)
    items = data.get("content", data if isinstance(data, list) else [])

    for item in items:
        if item.get("name") == inst_name:
            inst_id = int(item["modelId"])
            print(f"      -> Institution already exists (modelId={inst_id}).")
            return inst_id

    if items:
        first = items[0]
        inst_id = int(first["modelId"])
        first["name"] = inst_name
        first["urlSuffix"] = first.get("urlSuffix") or url_suffix
        first["active"] = True
        _, upd_body = http_request(f"{base_url}/admin-api/v1/institution", method="PUT", headers=headers, data=json.dumps(first).encode("utf-8"))
        updated = json.loads(upd_body)
        print(f"      -> Updated primary institution to '{inst_name}' (modelId={updated.get('modelId', inst_id)}).")
        return int(updated.get("modelId", inst_id))

    _, create_body = http_request(
        f"{base_url}/admin-api/v1/institution",
        method="POST",
        headers=headers,
        data=json.dumps({"name": inst_name, "urlSuffix": url_suffix, "active": True}).encode("utf-8"),
    )
    created = json.loads(create_body)
    inst_id = int(created["modelId"])
    print(f"      -> Created institution '{inst_name}' (modelId={inst_id}).")
    return inst_id


def create_lms_setup(base_url: str, token: str, inst_id: int, env: dict):
    lms_type = env.get("BOOTSTRAP_LMS_TYPE", "NONE").strip().upper()
    if not lms_type or lms_type == "NONE":
        print("[4/4] LMS integration set to NONE — skipping Assessment Tool Setup.")
        return

    lms_name = env.get("BOOTSTRAP_LMS_NAME", f"{lms_type} Primary")
    lms_url = env.get("BOOTSTRAP_LMS_URL", "").strip()
    if not lms_url:
        print("[4/4] BOOTSTRAP_LMS_URL is empty — skipping Assessment Tool Setup.")
        return

    print(f"[4/4] Registering LMS Setup '{lms_name}' ({lms_type}) ...")
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"}
    _, existing_body = http_request(f"{base_url}/admin-api/v1/lms-setup?page_size=50", method="GET", headers=headers)
    existing_data = json.loads(existing_body)
    for item in existing_data.get("content", existing_data if isinstance(existing_data, list) else []):
        if item.get("name") == lms_name:
            print(f"      -> LMS Setup '{lms_name}' already exists (modelId={item.get('modelId')}).")
            return

    payload = {
        "institutionId": inst_id,
        "name": lms_name,
        "lmsType": lms_type,
        "lmsApiUrl": lms_url,
        "lmsApiAccountName": env.get("BOOTSTRAP_LMS_USER", "").strip(),
        "lmsApiAccountPassword": env.get("BOOTSTRAP_LMS_PWD", "").strip(),
        "lmsApiToken": env.get("BOOTSTRAP_LMS_TOKEN", "").strip(),
        "active": True,
    }
    _, created_body = http_request(f"{base_url}/admin-api/v1/lms-setup", method="POST", headers=headers, data=json.dumps(payload).encode("utf-8"))
    created = json.loads(created_body)
    lms_id = created.get("modelId")
    print(f"      -> Created LMS Setup '{lms_name}' (modelId={lms_id}).")

    if lms_id and not created.get("active", False):
        try:
            http_request(f"{base_url}/admin-api/v1/lms-setup/{lms_id}/active", method="POST", headers=headers)
            print(f"      -> Activated LMS Setup (modelId={lms_id}).")
        except Exception as exc:
            print(f"      -> Note: Could not auto-activate LMS Setup ({exc}).")


def main():
    env_file = os.environ.get("SEB_ENV_FILE", "/opt/seb-server-setup/.env")
    env = load_env(env_file)
    internal_url = env.get("BOOTSTRAP_INTERNAL_URL", "http://127.0.0.1:8080").rstrip("/")
    client_id = env.get("sebserver_webservice_api_admin_clientId", "seb-server-admin")
    client_secret = env.get("sebserver_webservice_api_admin_clientSecret") or env.get("SEBSERVER_PWD", "")
    admin_user = env.get("SEBSERVER_INIT_ADMIN_USER", "admin")
    admin_pwd = env.get("SEBSERVER_INIT_ADMIN_PWD", "")
    inst_name = env.get("SEBSERVER_INIT_INSTITUTION_NAME", "Default Institution")

    if not client_secret or not admin_pwd:
        print("ERROR: Missing SEBSERVER_PWD or SEBSERVER_INIT_ADMIN_PWD in .env", file=sys.stderr)
        sys.exit(1)

    wait_for_seb_server(internal_url)
    token = get_oauth_token(internal_url, client_id, client_secret, admin_user, admin_pwd)
    inst_id = create_or_update_institution(internal_url, token, inst_name)
    create_lms_setup(internal_url, token, inst_id, env)
    print("SUCCESS: Post-boot REST API bootstrap completed.")


if __name__ == "__main__":
    main()
