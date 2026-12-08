#!/usr/bin/env python3
"""Verify the role-mapping fix against a temporary copy of the migrated database.

The project tickets.db is copied, never modified. A known synthetic password is
installed only in the copy so that an existing migrated user can be logged in.
No secret, password, token, or hash is written to the evidence output.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "Day12_RBAC_Security_Lab" / "evidence"
SOURCE_DB = ROOT / "tickets.db"

PASSWORD = "Migrated-" + secrets.token_urlsafe(18) + "!aA1"
RESULTS: list[dict] = []


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def record(
    check_id: str,
    scenario: str,
    method: str,
    path: str,
    expected,
    actual,
    *,
    observed=None,
    passed: bool | None = None,
) -> None:
    if passed is None:
        if isinstance(expected, (list, tuple, set)):
            passed = actual in expected
        else:
            passed = actual == expected
    entry = {
        "id": check_id,
        "scenario": scenario,
        "request": f"{method} {path}",
        "expected": sorted(expected) if isinstance(expected, (list, tuple, set)) else expected,
        "actual": actual,
        "result": "PASS" if passed else "FAIL",
    }
    if observed is not None:
        entry["observed"] = observed
    RESULTS.append(entry)
    print(f"[{entry['result']}] {check_id} {scenario}: expected {entry['expected']}, got {actual}")


def main() -> int:
    base = Path(os.environ.get("TEMP", tempfile.gettempdir())) / "opencode"
    base.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="day12-fixed-migrated-", dir=base))
    copy_db = work / "tickets-copy.db"
    log_path = work / "uvicorn.log"
    shutil.copy2(SOURCE_DB, copy_db)

    os.environ["DATABASE_URL"] = f"sqlite:///{copy_db.as_posix()}"
    os.environ["SECRET_KEY"] = secrets.token_urlsafe(48)
    os.environ["LOGIN_RATE_LIMIT_MAX_EMAIL_FAILURES"] = "100"
    os.environ["LOGIN_RATE_LIMIT_MAX_IP_FAILURES"] = "100"
    os.environ["PYTHONUNBUFFERED"] = "1"
    sys.path.insert(0, str(ROOT))

    from app.auth import hash_password

    connection = sqlite3.connect(copy_db, timeout=10)
    try:
        first_user = connection.execute(
            "SELECT id, email, role FROM users ORDER BY id LIMIT 1"
        ).fetchone()
        if first_user is None:
            raise RuntimeError("No users found in database copy")
        user_id, email, raw_role = first_user
        own_ticket = connection.execute(
            "SELECT id FROM tickets WHERE user_id = ? ORDER BY id LIMIT 1",
            (user_id,),
        ).fetchone()
        other_ticket = connection.execute(
            "SELECT id FROM tickets WHERE user_id != ? ORDER BY id LIMIT 1",
            (user_id,),
        ).fetchone()
        user_count = connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        connection.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (hash_password(PASSWORD), user_id),
        )
        connection.commit()
    finally:
        connection.close()

    if own_ticket is None:
        raise RuntimeError("The first migrated user has no ticket to read")

    own_ticket_id = own_ticket[0]
    other_ticket_id = other_ticket[0] if other_ticket else None

    port = free_port()
    log_file = log_path.open("w", encoding="utf-8")
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--no-access-log",
            "--log-level",
            "warning",
        ],
        cwd=str(ROOT),
        env=os.environ.copy(),
        stdout=log_file,
        stderr=subprocess.STDOUT,
        text=True,
    )
    client = httpx.Client(
        base_url=f"http://127.0.0.1:{port}", timeout=15.0, trust_env=False
    )
    try:
        deadline = time.monotonic() + 30
        ready = False
        while time.monotonic() < deadline:
            if process.poll() is not None:
                break
            try:
                if client.get("/health").status_code == 200:
                    ready = True
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.2)
        if not ready:
            raise RuntimeError("Application did not become ready")

        health = client.get("/health")
        record("F01", "Health endpoint", "GET", "/health", 200, health.status_code)

        record(
            "F02",
            "Existing migrated user keeps lowercase employee role",
            "DB",
            "SELECT role",
            "employee",
            raw_role,
            observed={"email": email, "user_id": user_id},
            passed=raw_role == "employee",
        )

        login_response = client.post(
            "/token",
            data={"username": email, "password": PASSWORD},
        )
        record("F03", "Existing migrated user can log in", "POST", "/token", 200, login_response.status_code)
        if login_response.status_code != 200:
            raise RuntimeError("Existing-user login failed")

        token = login_response.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        users_response = client.get("/users")
        users = users_response.json() if users_response.status_code == 200 else []
        record(
            "F04",
            "Public GET /users works after the fix",
            "GET",
            "/users",
            200,
            users_response.status_code,
        )
        record(
            "F05",
            "GET /users preserves public shape and user count",
            "GET",
            "/users",
            {"user_count": user_count, "keys": ["email", "id", "name"]},
            {
                "user_count": len(users),
                "keys": sorted(users[0].keys()) if users else [],
            },
            passed=len(users) == user_count
            and bool(users)
            and {"id", "name", "email"} <= set(users[0])
            and "password_hash" not in users[0],
        )

        tickets_response = client.get("/tickets", headers=headers)
        tickets = tickets_response.json() if tickets_response.status_code == 200 else []
        record(
            "F06",
            "Authenticated ticket list works for existing user",
            "GET",
            "/tickets",
            200,
            tickets_response.status_code,
        )
        record(
            "F07",
            "Existing employee ticket list remains owner-scoped",
            "GET",
            "/tickets",
            "own tickets only",
            [ticket["user_id"] for ticket in tickets],
            passed=bool(tickets) and all(ticket["user_id"] == user_id for ticket in tickets),
        )

        own_response = client.get(f"/tickets/{own_ticket_id}", headers=headers)
        record(
            "F08",
            "Existing user reads own migrated ticket",
            "GET",
            f"/tickets/{own_ticket_id}",
            200,
            own_response.status_code,
            observed={"ticket_id": own_ticket_id, "user_id": user_id},
        )

        if other_ticket_id is not None:
            other_response = client.get(f"/tickets/{other_ticket_id}", headers=headers)
            record(
                "F09",
                "Existing user is still denied another user's ticket",
                "GET",
                f"/tickets/{other_ticket_id}",
                403,
                other_response.status_code,
            )

        passed = sum(1 for item in RESULTS if item["result"] == "PASS")
        failed = len(RESULTS) - passed
        payload = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "method": (
                "Live HTTP requests against the real FastAPI app under uvicorn, "
                "using a temporary copy of the migrated tickets.db. A known "
                "synthetic password hash was installed only in the copy."
            ),
            "database": "Temporary copy of tickets.db; deleted after the run.",
            "source_database": "tickets.db (not modified)",
            "summary": {"total": len(RESULTS), "passed": passed, "failed": failed},
            "results": RESULTS,
        }
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        (EVIDENCE / "existing-db-after-fix-output.json").write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8"
        )
        lines = [
            "Existing Migrated Database Verification After Role-Mapping Fix",
            "===============================================================",
            f"Generated: {payload['generated_at']}",
            f"Method: {payload['method']}",
            f"Result: {passed} passed, {failed} failed",
            "",
            "| ID | Request | Expected | Actual | Result | Scenario |",
            "|---|---|---|---|---|---|",
        ]
        for item in RESULTS:
            lines.append(
                f"| {item['id']} | `{item['request']}` | {item['expected']} | "
                f"{item['actual']} | {item['result']} | {item['scenario']} |"
            )
        (EVIDENCE / "existing-db-after-fix-output.txt").write_text(
            "\n".join(lines) + "\n", encoding="utf-8"
        )
        print(f"Summary: {passed} passed, {failed} failed, {len(RESULTS)} total")
        return 0 if failed == 0 else 1
    finally:
        client.close()
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)
        log_file.close()
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
