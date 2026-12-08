#!/usr/bin/env python3
"""Read-only confirmation of the migrated-role defect on a database copy.

This script never opens the project's tickets.db for writing. It copies the file
to a temporary location, then starts the real app against the copy.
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
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import jwt

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "Day12_RBAC_Security_Lab" / "evidence"
SOURCE_DB = ROOT / "tickets.db"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main() -> int:
    base = Path(os.environ.get("TEMP", tempfile.gettempdir())) / "opencode"
    base.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="day12-existing-db-", dir=base))
    copy_db = work / "tickets-copy.db"
    log_path = work / "uvicorn.log"
    shutil.copy2(SOURCE_DB, copy_db)

    os.environ["DATABASE_URL"] = f"sqlite:///{copy_db.as_posix()}"
    os.environ["SECRET_KEY"] = secrets.token_urlsafe(48)
    os.environ["LOGIN_RATE_LIMIT_MAX_EMAIL_FAILURES"] = "100"
    os.environ["LOGIN_RATE_LIMIT_MAX_IP_FAILURES"] = "100"
    os.environ["PYTHONUNBUFFERED"] = "1"
    sys.path.insert(0, str(ROOT))

    connection = sqlite3.connect(copy_db, timeout=10)
    try:
        raw_roles = connection.execute(
            "SELECT role, COUNT(*) FROM users GROUP BY role"
        ).fetchall()
        first_user = connection.execute(
            "SELECT id, email FROM users ORDER BY id LIMIT 1"
        ).fetchone()
    finally:
        connection.close()

    if first_user is None:
        raise RuntimeError("No users found in database copy")

    user_id, email = first_user
    orm_result: dict = {}
    try:
        from app.database import SessionLocal
        from app.models import User

        session = SessionLocal()
        try:
            user = session.get(User, user_id)
            orm_result = {
                "status": "read succeeded",
                "user_id": user.id if user else None,
                "role": getattr(user, "role", None),
            }
        finally:
            session.close()
    except Exception as exc:  # noqa: BLE001
        orm_result = {
            "status": "read failed",
            "exception": type(exc).__name__,
            "message": str(exc).splitlines()[0],
        }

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

        login_response = client.post(
            "/token",
            data={
                "username": email,
                "password": "Irrelevant-" + secrets.token_urlsafe(12) + "!aA1",
            },
        )
        health_response = client.get("/health")
        users_response = client.get("/users")
        token = jwt.encode(
            {
                "sub": str(user_id),
                "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
            },
            os.environ["SECRET_KEY"],
            algorithm="HS256",
        )
        authenticated_response = client.get(
            "/tickets",
            headers={"Authorization": f"Bearer {token}"},
        )

        result = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "method": (
                "Live POST /token against the real FastAPI app under uvicorn, "
                "using a temporary copy of the migrated tickets.db. "
                "The project database was copied read-only and never modified."
            ),
            "database_copy": "temporary SQLite copy, deleted after run",
            "raw_role_values": [{"role": role, "count": count} for role, count in raw_roles],
            "first_user": {"id": user_id, "email": email},
            "orm_read": orm_result,
            "health_status": health_response.status_code,
            "login_status": login_response.status_code,
            "login_body": login_response.text[:200],
            "public_users_status": users_response.status_code,
            "public_users_body": users_response.text[:200],
            "authenticated_tickets_status": authenticated_response.status_code,
            "authenticated_tickets_body": authenticated_response.text[:200],
            "expected_model_values": ["EMPLOYEE", "AGENT"],
        }

        EVIDENCE.mkdir(parents=True, exist_ok=True)
        (EVIDENCE / "existing-db-role-defect-output.json").write_text(
            json.dumps(result, indent=2) + "\n", encoding="utf-8"
        )
        lines = [
            "Existing Database Role Defect Check",
            "===================================",
            f"Generated: {result['generated_at']}",
            f"Method: {result['method']}",
            f"Raw role values: {result['raw_role_values']}",
            f"ORM read: {result['orm_read']}",
            f"GET /health: {result['health_status']}",
            f"POST /token for existing user: {result['login_status']}",
            f"GET /users: {result['public_users_status']}",
            f"GET /tickets with a signed token for an existing user: "
            f"{result['authenticated_tickets_status']}",
            f"Expected enum values: {result['expected_model_values']}",
        ]
        (EVIDENCE / "existing-db-role-defect-output.txt").write_text(
            "\n".join(lines) + "\n", encoding="utf-8"
        )
        print("\n".join(lines))
        return 0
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
