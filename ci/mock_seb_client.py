#!/usr/bin/env python3
"""
SEB Server 3.0 Mock Client & Concurrent Load-Test Runner for Automated & Regression Testing
Simulates single or concurrent student SEB desktop client exam handshakes, indicator events,
periodic ping heartbeats, proctor remote instruction polling (e.g., SEB_QUIT),
and clean exam disconnect against SEB Server's /exam-api endpoints.

Author: Nexterday (https://github.com/Nexterday)
Copyright (c) 2026 ETH Zurich
License: GNU General Public License v3.0 (GPL-3.0)
"""

import argparse
import base64
import concurrent.futures
import json
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple


class MockSEBClient:
    """Zero-dependency mock Safe Exam Browser desktop client for CI/CD regression & load tests."""

    def __init__(
        self,
        base_url: str,
        exam_id: str,
        client_id: str = "seb-client",
        client_secret: str = "seb-client-secret",
        student_identifier: str = "ci-student-001",
        os_name: str = "Windows 11 Enterprise 23H2",
        seb_version: str = "3.7.0",
        timeout: int = 20,
        institution_id: str = "1",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.exam_id = str(exam_id)
        self.institution_id = str(institution_id)
        self.client_id = client_id
        self.client_secret = client_secret
        self.student_identifier = student_identifier
        self.os_name = os_name
        self.seb_version = seb_version
        self.timeout = timeout

        self.access_token: Optional[str] = None
        self.connection_token: Optional[str] = None
        self.ping_number: int = 0
        self.received_instructions: List[Dict[str, Any]] = []

    def _request(
        self,
        method: str,
        path: str,
        data: Optional[bytes] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Tuple[int, str, Dict[str, str]]:
        url = f"{self.base_url}{path}"
        req_headers = headers.copy() if headers else {}
        req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                resp_headers = {k.lower(): v for k, v in resp.headers.items()}
                return resp.status, body, resp_headers
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"HTTP {exc.code} on {method} {path}: {err_body}"
            ) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"Network error on {method} {path}: {exc.reason}"
            ) from exc

    def authenticate_oauth(self) -> str:
        """Obtain OAuth2 client_credentials token used by SEB client exam-api calls."""
        basic_raw = f"{self.client_id}:{self.client_secret}".encode("utf-8")
        basic_b64 = base64.b64encode(basic_raw).decode("ascii")

        payload = urllib.parse.urlencode({"grant_type": "client_credentials"}).encode(
            "utf-8"
        )
        headers = {
            "Authorization": f"Basic {basic_b64}",
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        }
        status, body, _ = self._request("POST", "/oauth/token", data=payload, headers=headers)
        if status != 200:
            raise RuntimeError(f"Unexpected OAuth status {status}: {body}")

        parsed = json.loads(body)
        token = parsed.get("access_token")
        if not token:
            raise RuntimeError(f"No access_token returned in OAuth payload: {body}")

        self.access_token = token
        return token

    def handshake(self) -> str:
        """
        Execute SEB Exam-API Handshake:
        1. POST /exam-api/v1/handshake (create connection token)
        2. PATCH /exam-api/v1/handshake (confirm client environment & exam ID)
        3. PUT /exam-api/v1/handshake (establish active exam session)
        """
        if not self.access_token:
            self.authenticate_oauth()

        auth_headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        }

        create_form = urllib.parse.urlencode(
            {
                "institutionId": self.institution_id,
                "examId": self.exam_id,
                "client_id": self.student_identifier,
            }
        ).encode("utf-8")
        _, body, headers = self._request(
            "POST", "/exam-api/v1/handshake", data=create_form, headers=auth_headers
        )

        conn_token = headers.get("sebconnectiontoken")
        if not conn_token and body:
            try:
                parsed = json.loads(body)
                conn_token = parsed.get("connectionToken") or parsed.get("sebConnectionToken")
            except json.JSONDecodeError:
                pass

        if not conn_token:
            raise RuntimeError(
                f"Handshake POST did not return SEBConnectionToken header or JSON field. Body: {body}"
            )

        self.connection_token = conn_token

        session_headers = {
            "Authorization": f"Bearer {self.access_token}",
            "SEBConnectionToken": self.connection_token,
            "Content-Type": "application/x-www-form-urlencoded",
        }
        patch_form = urllib.parse.urlencode(
            {
                "examId": self.exam_id,
                "seb_os_name": self.os_name,
                "seb_version": self.seb_version,
                "seb_machine_name": f"CI-LAB-{self.student_identifier.upper()}",
                "seb_user_session_id": self.student_identifier,
            }
        ).encode("utf-8")
        self._request(
            "PATCH", "/exam-api/v1/handshake", data=patch_form, headers=session_headers
        )

        put_form = urllib.parse.urlencode(
            {
                "examId": self.exam_id,
                "seb_user_session_id": self.student_identifier,
            }
        ).encode("utf-8")
        self._request(
            "PUT", "/exam-api/v1/handshake", data=put_form, headers=session_headers
        )

        return self.connection_token

    def send_indicator_event(
        self,
        event_type: str = "INFO_LOG",
        numeric_value: float = 85.0,
        text_value: str = "Battery 85%, WLAN Strong",
    ) -> None:
        """Send a telemetry indicator event (battery, WLAN, focus alert, etc.)."""
        if not self.connection_token:
            raise RuntimeError("Cannot send event before handshake() completes.")

        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "SEBConnectionToken": self.connection_token,
            "Content-Type": "application/json",
        }
        event_payload = json.dumps(
            {
                "type": event_type,
                "timestamp": int(time.time() * 1000),
                "numericValue": numeric_value,
                "text": text_value,
            }
        ).encode("utf-8")

        self._request("POST", "/exam-api/v1/seblog", data=event_payload, headers=headers)

    def send_ping(self) -> Optional[Dict[str, Any]]:
        """
        Send periodic heartbeat ping to /exam-api/v1/sebping.
        Returns any proctor instruction (such as SEB_QUIT or SEB_RECONFIGURE) if queued.
        """
        if not self.connection_token:
            raise RuntimeError("Cannot send ping before handshake() completes.")

        self.ping_number += 1
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "SEBConnectionToken": self.connection_token,
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        }
        ping_form = urllib.parse.urlencode(
            {
                "timestamp": int(time.time() * 1000),
                "ping-number": self.ping_number,
            }
        ).encode("utf-8")

        _, body, _ = self._request(
            "POST", "/exam-api/v1/sebping", data=ping_form, headers=headers
        )

        if body and body.strip():
            try:
                instruction = json.loads(body)
                if instruction:
                    self.received_instructions.append(instruction)
                    return instruction
            except json.JSONDecodeError:
                return {"raw": body.strip()}
        return None

    def close_session(self) -> None:
        """Gracefully close the SEB client session via DELETE /exam-api/v1/handshake."""
        if not self.connection_token:
            return

        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "SEBConnectionToken": self.connection_token,
            "Content-Type": "application/x-www-form-urlencoded",
        }
        self._request("DELETE", "/exam-api/v1/handshake", headers=headers)
        self.connection_token = None


def dispatch_proctor_quit_via_admin_api(
    base_url: str,
    admin_user: str,
    admin_password: str,
    exam_id: str,
    connection_token: str,
    admin_client_secret: str,
    admin_client_id: str = "guiClient",
) -> None:
    """
    Helper for regression tests: authenticates as a proctor/admin and sends
    a remote SEB_QUIT instruction to the active mock client session.
    """
    basic_raw = f"{admin_client_id}:{admin_client_secret}".encode("utf-8")
    basic_b64 = base64.b64encode(basic_raw).decode("ascii")

    oauth_data = urllib.parse.urlencode(
        {
            "grant_type": "password",
            "username": admin_user,
            "password": admin_password,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/oauth/token",
        data=oauth_data,
        headers={
            "Authorization": f"Basic {basic_b64}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        admin_token = json.loads(resp.read().decode("utf-8"))["access_token"]

    instruction_payload = json.dumps(
        {
            "examId": int(exam_id),
            "connectionToken": connection_token,
            "type": "SEB_QUIT",
            "attributes": {},
        }
    ).encode("utf-8")

    cmd_req = urllib.request.Request(
        f"{base_url.rstrip('/')}/admin-api/v1/monitoring/{exam_id}/instruction",
        data=instruction_payload,
        headers={
            "Authorization": f"Bearer {admin_token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(cmd_req, timeout=15) as resp:
        if resp.status not in (200, 201, 204):
            raise RuntimeError(f"Failed to dispatch proctor instruction: HTTP {resp.status}")


def _simulate_single_student_worker(
    idx: int,
    base_url: str,
    exam_id: str,
    student_prefix: str,
    client_id: str,
    client_secret: str,
    institution_id: str,
    pings: int,
    interval: float,
    ramp_up_delay: float,
) -> Dict[str, Any]:
    """Worker executed concurrently per simulated student in load-test mode."""
    if ramp_up_delay > 0:
        time.sleep(ramp_up_delay)

    student_id = f"{student_prefix}-{idx:04d}"
    client = MockSEBClient(
        base_url=base_url,
        exam_id=exam_id,
        client_id=client_id,
        client_secret=client_secret,
        student_identifier=student_id,
        institution_id=institution_id,
    )

    metrics: Dict[str, Any] = {
        "student_id": student_id,
        "success": False,
        "error": None,
        "handshake_ms": 0.0,
        "ping_ms_list": [],
        "total_ms": 0.0,
    }

    t_start = time.perf_counter()
    try:
        client.authenticate_oauth()

        t_hs0 = time.perf_counter()
        client.handshake()
        metrics["handshake_ms"] = (time.perf_counter() - t_hs0) * 1000.0

        client.send_indicator_event("INFO_LOG", 88.0, f"Battery 88%, {student_id} online")

        for p in range(pings):
            t_p0 = time.perf_counter()
            client.send_ping()
            metrics["ping_ms_list"].append((time.perf_counter() - t_p0) * 1000.0)
            if p < pings - 1 and interval > 0:
                time.sleep(interval)

        client.close_session()
        metrics["success"] = True
    except Exception as exc:
        metrics["error"] = str(exc)
    finally:
        metrics["total_ms"] = (time.perf_counter() - t_start) * 1000.0

    return metrics


def _percentile(sorted_vals: List[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    if f == c:
        return sorted_vals[f]
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


def run_load_test(args: argparse.Namespace) -> int:
    """Benchmark concurrent exam start spikes across N simulated SEB clients."""
    n = args.concurrent_students
    print(
        f"=== Starting SEB Server Exam Spike Load Test: {n} concurrent students, "
        f"{args.pings} pings each (ramp-up={args.ramp_up}s) ==="
    )
    suite_start = time.perf_counter()
    results: List[Dict[str, Any]] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=n) as pool:
        futures = []
        for idx in range(1, n + 1):
            delay = (args.ramp_up * (idx - 1) / max(n - 1, 1)) if n > 1 else 0.0
            futures.append(
                pool.submit(
                    _simulate_single_student_worker,
                    idx,
                    args.base_url,
                    args.exam_id,
                    args.student_id,
                    args.client_id,
                    args.client_secret,
                    args.institution_id,
                    args.pings,
                    args.interval,
                    delay,
                )
            )
        for fut in concurrent.futures.as_completed(futures):
            results.append(fut.result())

    elapsed_sec = time.perf_counter() - suite_start
    succeeded = [r for r in results if r["success"]]
    failed = [r for r in results if not r["success"]]

    hs_latencies = sorted(r["handshake_ms"] for r in succeeded)
    all_pings = sorted(p for r in succeeded for p in r["ping_ms_list"])

    summary = {
        "concurrent_students": n,
        "succeeded": len(succeeded),
        "failed": len(failed),
        "wall_time_sec": round(elapsed_sec, 3),
        "handshake_ms": {
            "avg": round(statistics.mean(hs_latencies), 2) if hs_latencies else 0.0,
            "p50": round(_percentile(hs_latencies, 50), 2),
            "p95": round(_percentile(hs_latencies, 95), 2),
            "p99": round(_percentile(hs_latencies, 99), 2),
            "max": round(max(hs_latencies), 2) if hs_latencies else 0.0,
        },
        "ping_ms": {
            "avg": round(statistics.mean(all_pings), 2) if all_pings else 0.0,
            "p50": round(_percentile(all_pings, 50), 2),
            "p95": round(_percentile(all_pings, 95), 2),
            "p99": round(_percentile(all_pings, 99), 2),
            "max": round(max(all_pings), 2) if all_pings else 0.0,
        },
    }

    print("\n--- Load Test Summary (JSON) ---")
    print(json.dumps(summary, indent=2))

    if failed:
        print(f"\nERROR: {len(failed)}/{n} simulated students failed:", file=sys.stderr)
        for item in failed[:10]:
            print(f"  - {item['student_id']}: {item['error']}", file=sys.stderr)
        return 1

    if args.max_p95_handshake_ms > 0 and summary["handshake_ms"]["p95"] > args.max_p95_handshake_ms:
        print(
            f"\nASSERTION FAILED: Handshake P95 latency ({summary['handshake_ms']['p95']} ms) "
            f"exceeded CI threshold ({args.max_p95_handshake_ms} ms).",
            file=sys.stderr,
        )
        return 1

    print("\nLoad test completed successfully within thresholds.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Mock SEB Client & Load-Test Runner for SEB Server 3.0 Automated/Regression Testing"
    )
    parser.add_argument("--base-url", default="http://localhost:8080/seb-web", help="SEB Server base URL")
    parser.add_argument("--exam-id", required=True, help="Target Exam ID in SEB Server")
    parser.add_argument("--student-id", default="ci-student", help="Simulated student ID or prefix")
    parser.add_argument("--client-id", default="seb-client", help="SEB Exam-API OAuth client ID")
    parser.add_argument("--client-secret", default="", help="SEB Exam-API OAuth client secret")
    parser.add_argument("--pings", type=int, default=3, help="Number of heartbeat pings per student")
    parser.add_argument("--interval", type=float, default=1.0, help="Seconds between heartbeat pings")
    parser.add_argument(
        "--concurrent-students",
        type=int,
        default=1,
        help="Number of concurrent simulated SEB clients (set >1 for exam-spike load testing)",
    )
    parser.add_argument(
        "--ramp-up",
        type=float,
        default=2.0,
        help="Seconds over which concurrent students stagger their initial connection",
    )
    parser.add_argument(
        "--max-p95-handshake-ms",
        type=float,
        default=0.0,
        help="Optional CI latency SLA assertion: fail if P95 handshake exceeds this value in ms",
    )
    parser.add_argument(
        "--test-proctor-quit",
        action="store_true",
        help="Simulate a proctor sending SEB_QUIT and assert the mock client receives it (single-client mode)",
    )
    parser.add_argument("--institution-id", default="1", help="Institution of the exam")
    parser.add_argument("--admin-client-secret", default="", help="SEBSERVER_PWD of the server (for --test-proctor-quit)")
    parser.add_argument("--admin-user", default="sebserver-admin", help="Admin username (for --test-proctor-quit)")
    parser.add_argument("--admin-password", default="", help="Admin password (for --test-proctor-quit)")
    args = parser.parse_args()

    if args.concurrent_students > 1:
        return run_load_test(args)

    client = MockSEBClient(
        base_url=args.base_url,
        exam_id=args.exam_id,
        client_id=args.client_id,
        client_secret=args.client_secret,
        student_identifier=args.student_id,
        institution_id=args.institution_id,
    )

    print(f"[1/5] Authenticating Exam-API OAuth2 client against {args.base_url}...")
    client.authenticate_oauth()

    print(f"[2/5] Performing SEB handshake for examId={args.exam_id}, student={args.student_id}...")
    conn_token = client.handshake()
    print(f"      Handshake established! SEBConnectionToken={conn_token[:12]}...")

    print("[3/5] Sending battery & network telemetry indicator events...")
    client.send_indicator_event("INFO_LOG", 92.0, "Battery 92%, WLAN OK")

    print(f"[4/5] Sending {args.pings} heartbeat pings...")
    for i in range(args.pings):
        instr = client.send_ping()
        print(f"      Ping #{client.ping_number} -> instruction={instr}")
        if i < args.pings - 1:
            time.sleep(args.interval)

    if args.test_proctor_quit:
        if not (args.admin_password and args.admin_client_secret):
            print("ERROR: --admin-password and --admin-client-secret are required when --test-proctor-quit is set.", file=sys.stderr)
            return 1
        print("[4b] Dispatching remote proctor SEB_QUIT command via Admin API...")
        dispatch_proctor_quit_via_admin_api(
            base_url=args.base_url,
            admin_user=args.admin_user,
            admin_password=args.admin_password,
            exam_id=args.exam_id,
            connection_token=conn_token,
            admin_client_secret=args.admin_client_secret,
        )
        quit_instr = None
        for _ in range(10):  # The server queues the instruction in the background.
            quit_instr = client.send_ping()
            if quit_instr:
                break
            time.sleep(1)
        print(f"      Post-command ping response: {quit_instr}")
        assert quit_instr and quit_instr.get("instruction") == "SEB_QUIT", (
            f"Expected SEB_QUIT instruction from server, got: {quit_instr}"
        )
        print("      ASSERTION PASSED: Client received SEB_QUIT instruction.")

    print("[5/5] Closing SEB client session cleanly...")
    client.close_session()
    print("Mock SEB client regression run completed successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
