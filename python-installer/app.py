# Author: Nexterday (https://github.com/Nexterday)
# Copyright (c) 2026 ETH Zurich
# License: GNU General Public License v3.0 (GPL-3.0)
import base64
import json
import os
import secrets
import subprocess
import sys
import threading
from pathlib import Path

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

HERE = Path(__file__).resolve().parent
HOST = os.getenv("WIZARD_HOST", "127.0.0.1")
PORT = int(os.getenv("WIZARD_PORT", "8088"))
UI_DIR = os.getenv("WIZARD_UI_DIR", str(HERE.parent / "ui"))
SCRIPT = os.getenv("WIZARD_DEPLOY_SCRIPT", str(HERE.parent / "bootstrap" / "deploy.py"))
STAMP_FILE = Path(os.getenv("STAMP_FILE", "/var/lib/seb-server/.wizard-completed"))
MAX_BODY = 64 * 1024


def new_setup_code() -> str:
    raw = base64.b32encode(secrets.token_bytes(10)).decode()
    return "-".join(raw[i:i + 4] for i in range(0, 16, 4))


CODE = os.getenv("WIZARD_SETUP_CODE") or new_setup_code()
app = FastAPI(title="SEB Server 3.0 Setup Wizard", docs_url=None, redoc_url=None, openapi_url=None)


def check_code(x_setup_code: str = Header(default="")) -> None:
    if not secrets.compare_digest(x_setup_code.strip().upper().encode(), CODE.upper().encode()):
        raise HTTPException(401, "The setup code is wrong. It is shown on the console of the server.")


@app.exception_handler(HTTPException)
async def http_error(_request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse({"ok": False, "message": exc.detail}, exc.status_code)


async def read_body(request: Request) -> bytes:
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY:
            raise HTTPException(413, "The request is too large.")
    return body


async def run_script(action: str, body: bytes) -> dict:
    """Hands the form to deploy.py and returns its answer."""
    proc = await run_in_threadpool(
        subprocess.run, [sys.executable, SCRIPT, action], input=body, stdout=subprocess.PIPE, check=False)
    try:
        result = json.loads(proc.stdout)
        return {"ok": result["ok"], "message": result["message"]}
    except (ValueError, KeyError) as exc:
        raise HTTPException(500, "The setup script failed. See the log of the wizard.") from exc


@app.post("/api/test-lms", dependencies=[Depends(check_code)])
async def test_lms(request: Request) -> dict:
    return await run_script("test-lms", await read_body(request))


@app.post("/api/deploy", dependencies=[Depends(check_code)])
async def deploy(request: Request) -> dict:
    result = await run_script("deploy", await read_body(request))
    if result["ok"] and os.getenv("EXIT_ON_DEPLOY") == "1":
        threading.Timer(1.5, os._exit, [0]).start()
    return result


app.mount("/", StaticFiles(directory=UI_DIR, html=True), name="ui")


def main() -> None:
    if STAMP_FILE.exists():
        print(f"The setup is complete already ({STAMP_FILE}). The wizard does not start.")
        return
    if os.getenv("SETUP_CODE_FILE"):
        fd = os.open(os.environ["SETUP_CODE_FILE"], os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(CODE + "\n")
    print(f"SEB Server 3.0 Setup Wizard: http://{HOST}:{PORT}\nSetup code: {CODE}", flush=True)
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
