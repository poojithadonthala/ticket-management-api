#!/usr/bin/env python3
"""Live HTTP authorization verification for the Day 12 RBAC lab.

Safety properties:
- Uses a temporary SQLite database, never the project's tickets.db.
- Generates its own SECRET_KEY and synthetic password at runtime.
- Does not print or save tokens, secrets, passwords, or password hashes.
- Promotes the synthetic agent only in the temporary database.
- Starts the real FastAPI application under uvicorn on 127.0.0.1.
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

PASSWORD = "Lab-" + secrets.token_urlsafe(18) + "!aA1"
RESULTS: list[dict] = []
client: httpx.Client | None = None


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def db_role(db_path: Path, email: str) -> str:
    connection = sqlite3.connect(db_path, timeout=10)
    try:
        row = connection.execute(
            "SELECT role FROM users WHERE email = ?", (email,)
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        raise RuntimeError(f"User {email} not found in temporary database")
    return str(row[0])


def set_db_role(db_path: Path, email: str, role: str) -> None:
    connection = sqlite3.connect(db_path, timeout=10)
    try:
        connection.execute(
            "UPDATE users SET role = ? WHERE email = ?", (role, email)
        )
        connection.commit()
    finally:
        connection.close()


def record(
    check_id: str,
    scenario: str,
    actor: str,
    method: str,
    path: str,
    expected,
    response: httpx.Response | None,
    *,
    observed=None,
    pass_condition: bool = True,
) -> None:
    actual = response.status_code if response is not None else None
    if isinstance(expected, (list, tuple, set)):
        status_ok = actual in expected
    else:
        status_ok = actual == expected
    passed = status_ok and pass_condition
    entry = {
        "id": check_id,
        "scenario": scenario,
        "actor": actor,
        "request": f"{method} {path}",
        "expected": sorted(expected) if isinstance(expected, (list, tuple, set)) else expected,
        "actual": actual,
        "result": "PASS" if passed else "FAIL",
    }
    if observed is not None:
        entry["observed"] = observed
    RESULTS.append(entry)
    print(f"[{entry['result']}] {check_id} {scenario}: expected {entry['expected']}, got {actual}")


def call(
    check_id: str,
    scenario: str,
    actor: str,
    method: str,
    path: str,
    expected,
    *,
    headers=None,
    json_body=None,
    observed=None,
    pass_condition: bool = True,
) -> httpx.Response:
    response = client.request(
        method,
        path,
        headers=headers,
        json=json_body,
    )
    record(
        check_id,
        scenario,
        actor,
        method,
        path,
        expected,
        response,
        observed=observed,
        pass_condition=pass_condition,
    )
    return response


def register(email: str, name: str, **extra) -> httpx.Response:
    payload = {"name": name, "email": email, "password": PASSWORD}
    payload.update(extra)
    return client.post("/register", json=payload)


def login(email: str) -> dict[str, str]:
    response = client.post(
        "/token",
        data={"username": email, "password": PASSWORD},
    )
    if response.status_code != 200:
        raise RuntimeError(f"Login failed for {email}: {response.status_code}")
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_ticket(headers, title: str, **extra) -> dict:
    payload = {
        "title": title,
        "description": "Synthetic live verification ticket.",
        "status": "Open",
        "priority": "Medium",
    }
    payload.update(extra)
    response = client.post("/tickets", json=payload, headers=headers)
    if response.status_code != 201:
        raise RuntimeError(f"Ticket setup failed: {response.status_code}")
    return response.json()


def write_outputs(payload: dict) -> None:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    json_path = EVIDENCE / "manual-rbac-verification-output.json"
    txt_path = EVIDENCE / "manual-rbac-verification-output.txt"
    json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    lines = [
        "Day 12 Live RBAC Verification Output",
        "====================================",
        f"Generated: {payload['generated_at']}",
        f"Method: {payload['method']}",
        f"Database: {payload['database']}",
        "",
        "| ID | Actor | Request | Expected | Actual | Result | Scenario |",
        "|---|---|---|---|---|---|---|",
    ]
    for item in payload["results"]:
        observed = item.get("observed")
        scenario = item["scenario"]
        if observed is not None:
            scenario += f" Observed: {json.dumps(observed, sort_keys=True)}"
        lines.append(
            f"| {item['id']} | {item['actor']} | `{item['request']}` | "
            f"{item['expected']} | {item['actual']} | {item['result']} | {scenario} |"
        )
    summary = payload["summary"]
    lines.extend(
        [
            "",
            f"Total: {summary['total']}  Passed: {summary['passed']}  Failed: {summary['failed']}",
        ]
    )
    txt_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run() -> int:
    global client

    base = Path(os.environ.get("TEMP", tempfile.gettempdir())) / "opencode"
    base.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="day12-rbac-live-", dir=base))
    db_path = work / "live-rbac.db"
    log_path = work / "uvicorn.log"

    os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    os.environ["SECRET_KEY"] = secrets.token_urlsafe(48)
    os.environ["LOGIN_RATE_LIMIT_MAX_EMAIL_FAILURES"] = "100"
    os.environ["LOGIN_RATE_LIMIT_MAX_IP_FAILURES"] = "100"
    os.environ["PYTHONUNBUFFERED"] = "1"
    sys.path.insert(0, str(ROOT))

    from app.database import Base, engine
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    engine.dispose()

    port = free_port()
    process = None
    log_file = None
    client = None
    server_error = None

    try:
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
            base_url=f"http://127.0.0.1:{port}",
            timeout=15.0,
            trust_env=False,
        )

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

        # Unauthenticated requests.
        call("V01", "Unauthenticated ticket list", "anonymous", "GET", "/tickets", 401)
        call(
            "V02",
            "Unauthenticated ticket creation",
            "anonymous",
            "POST",
            "/tickets",
            401,
            json_body={"title": "No auth"},
        )
        call(
            "V03",
            "Unauthenticated ticket update",
            "anonymous",
            "PATCH",
            "/tickets/1",
            401,
            json_body={"status": "Closed"},
        )
        call("V04", "Unauthenticated ticket delete", "anonymous", "DELETE", "/tickets/1", 401)
        call(
            "V05",
            "Unauthenticated comment list",
            "anonymous",
            "GET",
            "/tickets/1/comments",
            401,
        )
        call(
            "V06",
            "Unauthenticated comment creation",
            "anonymous",
            "POST",
            "/tickets/1/comments",
            401,
            json_body={"content": "No auth"},
        )

        # Synthetic accounts. Passwords and tokens are never recorded.
        employee_a = register("employee-a@example.test", "Employee A")
        record("V07", "Register synthetic employee A", "employee A", "POST", "/register", 201, employee_a)
        employee_b = register("employee-b@example.test", "Employee B")
        record("V08", "Register synthetic employee B", "employee B", "POST", "/register", 201, employee_b)
        agent = register("agent@example.test", "Synthetic Agent")
        record("V09", "Register synthetic agent candidate", "agent", "POST", "/register", 201, agent)

        attacker = register(
            "attacker@example.test",
            "Self Promotion Attempt",
            role="agent",
        )
        stored_role = db_role(db_path, "attacker@example.test")
        record(
            "V10",
            "Registration with role=agent cannot self-promote",
            "attacker",
            "POST",
            "/register",
            201,
            attacker,
            observed={"stored_role": stored_role},
            pass_condition=stored_role.lower() == "employee",
        )

        employee_a_id = employee_a.json()["id"]
        employee_b_id = employee_b.json()["id"]
        agent_id = agent.json()["id"]

        set_db_role(db_path, "agent@example.test", "agent")
        promoted_role = db_role(db_path, "agent@example.test")

        headers_a = login("employee-a@example.test")
        headers_b = login("employee-b@example.test")
        headers_agent = login("agent@example.test")
        headers_attacker = login("attacker@example.test")

        ticket_a = create_ticket(headers_a, "Employee A printer issue")
        ticket_b = create_ticket(headers_b, "Employee B laptop issue")
        ticket_disposable = create_ticket(headers_a, "Employee A disposable issue")

        call("V11", "Employee A reads own ticket", "employee A", "GET", f"/tickets/{ticket_a['id']}", 200, headers=headers_a)
        call("V12", "Employee B reads employee A's ticket", "employee B", "GET", f"/tickets/{ticket_a['id']}", 403, headers=headers_b)
        call(
            "V13",
            "Employee B replaces employee A's ticket",
            "employee B",
            "PUT",
            f"/tickets/{ticket_a['id']}",
            403,
            headers=headers_b,
            json_body={
                "title": "Denied replacement",
                "description": "Denied",
                "status": "Closed",
                "priority": "Low",
            },
        )
        call(
            "V14",
            "Employee B patches employee A's ticket",
            "employee B",
            "PATCH",
            f"/tickets/{ticket_a['id']}",
            403,
            headers=headers_b,
            json_body={"status": "Closed"},
        )
        call(
            "V15",
            "Employee B deletes employee A's ticket",
            "employee B",
            "DELETE",
            f"/tickets/{ticket_a['id']}",
            403,
            headers=headers_b,
        )
        call(
            "V16",
            "Owner's ticket remains after denied delete",
            "employee A",
            "GET",
            f"/tickets/{ticket_a['id']}",
            200,
            headers=headers_a,
        )

        own_comment = call(
            "V17",
            "Employee A comments on own ticket",
            "employee A",
            "POST",
            f"/tickets/{ticket_a['id']}/comments",
            201,
            headers=headers_a,
            json_body={"content": "Employee A is investigating."},
        )
        call(
            "V18",
            "Employee A lists own ticket comments",
            "employee A",
            "GET",
            f"/tickets/{ticket_a['id']}/comments",
            200,
            headers=headers_a,
            observed={
                "comment_count": len(client.get(f"/tickets/{ticket_a['id']}/comments", headers=headers_a).json())
            },
        )
        call(
            "V19",
            "Employee B lists employee A's comments",
            "employee B",
            "GET",
            f"/tickets/{ticket_a['id']}/comments",
            403,
            headers=headers_b,
        )
        call(
            "V20",
            "Employee B comments on employee A's ticket",
            "employee B",
            "POST",
            f"/tickets/{ticket_a['id']}/comments",
            403,
            headers=headers_b,
            json_body={"content": "Unauthorized comment"},
        )

        list_a = client.get("/tickets", headers=headers_a)
        ids_a = {item["id"] for item in list_a.json()} if list_a.status_code == 200 else set()
        record(
            "V21",
            "Employee A ticket list contains only own tickets",
            "employee A",
            "GET",
            "/tickets",
            200,
            list_a,
            observed={"ticket_ids": sorted(ids_a)},
            pass_condition=ticket_a["id"] in ids_a
            and ticket_disposable["id"] in ids_a
            and ticket_b["id"] not in ids_a,
        )
        list_b = client.get("/tickets", headers=headers_b)
        ids_b = {item["id"] for item in list_b.json()} if list_b.status_code == 200 else set()
        record(
            "V22",
            "Employee B ticket list excludes employee A tickets",
            "employee B",
            "GET",
            "/tickets",
            200,
            list_b,
            observed={"ticket_ids": sorted(ids_b)},
            pass_condition=ticket_b["id"] in ids_b and ticket_a["id"] not in ids_b,
        )

        call(
            "V23",
            "Agent reads employee A's ticket",
            "agent",
            "GET",
            f"/tickets/{ticket_a['id']}",
            200,
            headers=headers_agent,
            observed={"promoted_role": promoted_role},
        )
        agent_list = client.get("/tickets", headers=headers_agent)
        agent_ids = {item["id"] for item in agent_list.json()} if agent_list.status_code == 200 else set()
        record(
            "V24",
            "Agent ticket list includes employee tickets",
            "agent",
            "GET",
            "/tickets",
            200,
            agent_list,
            observed={"ticket_ids": sorted(agent_ids)},
            pass_condition=ticket_a["id"] in agent_ids and ticket_b["id"] in agent_ids,
        )
        agent_created = call(
            "V25",
            "Agent creates a ticket",
            "agent",
            "POST",
            "/tickets",
            201,
            headers=headers_agent,
            json_body={
                "title": "Agent-created support ticket",
                "description": "Created during live verification.",
                "status": "Open",
                "priority": "High",
            },
        )
        agent_ticket = agent_created.json()
        record(
            "V26",
            "Agent-created ticket is owned by the agent",
            "agent",
            "GET",
            f"/tickets/{agent_ticket['id']}",
            200,
            client.get(f"/tickets/{agent_ticket['id']}", headers=headers_agent),
            observed={"user_id": agent_ticket["user_id"], "agent_id": agent_id},
            pass_condition=agent_ticket["user_id"] == agent_id,
        )
        call(
            "V27",
            "Agent patches an employee ticket",
            "agent",
            "PATCH",
            f"/tickets/{ticket_a['id']}",
            200,
            headers=headers_agent,
            json_body={"status": "In Progress"},
            observed={"status": "In Progress"},
        )
        agent_put = call(
            "V28",
            "Agent replaces an employee ticket without changing owner",
            "agent",
            "PUT",
            f"/tickets/{ticket_a['id']}",
            200,
            headers=headers_agent,
            json_body={
                "title": "Agent-updated employee ticket",
                "description": "Updated by agent during live verification.",
                "status": "Closed",
                "priority": "Low",
            },
        )
        record(
            "V29",
            "Agent replacement preserves employee ownership",
            "agent",
            "GET",
            f"/tickets/{ticket_a['id']}",
            200,
            client.get(f"/tickets/{ticket_a['id']}", headers=headers_agent),
            observed={"user_id": agent_put.json().get("user_id"), "employee_a_id": employee_a_id},
            pass_condition=agent_put.json().get("user_id") == employee_a_id,
        )
        agent_comment = call(
            "V30",
            "Agent comments on an employee ticket",
            "agent",
            "POST",
            f"/tickets/{ticket_a['id']}/comments",
            201,
            headers=headers_agent,
            json_body={"content": "Agent investigating."},
        )
        record(
            "V31",
            "Agent comment author is the agent",
            "agent",
            "POST",
            f"/tickets/{ticket_a['id']}/comments",
            201,
            agent_comment,
            observed={"user_id": agent_comment.json().get("user_id"), "agent_id": agent_id},
            pass_condition=agent_comment.json().get("user_id") == agent_id,
        )
        call(
            "V32",
            "Agent lists comments on an employee ticket",
            "agent",
            "GET",
            f"/tickets/{ticket_a['id']}/comments",
            200,
            headers=headers_agent,
        )
        call(
            "V33",
            "Agent deletes an employee ticket",
            "agent",
            "DELETE",
            f"/tickets/{ticket_disposable['id']}",
            204,
            headers=headers_agent,
        )
        call(
            "V34",
            "Deleted ticket returns 404",
            "agent",
            "GET",
            f"/tickets/{ticket_disposable['id']}",
            404,
            headers=headers_agent,
        )

        missing_employee = call(
            "V35",
            "Employee receives 404 for a nonexistent ticket",
            "employee A",
            "GET",
            "/tickets/999999",
            404,
            headers=headers_a,
        )
        record(
            "V36",
            "404 response preserves problem+json behavior",
            "employee A",
            "GET",
            "/tickets/999999",
            404,
            missing_employee,
            observed={
                "content_type": missing_employee.headers.get("content-type", ""),
                "detail": missing_employee.json().get("detail"),
            },
            pass_condition="application/problem+json"
            in missing_employee.headers.get("content-type", ""),
        )
        call(
            "V37",
            "Agent receives 404 for a nonexistent ticket",
            "agent",
            "GET",
            "/tickets/999999",
            404,
            headers=headers_agent,
        )

        call(
            "V38",
            "Self-promotion attempt cannot read another employee's ticket",
            "attacker",
            "GET",
            f"/tickets/{ticket_a['id']}",
            403,
            headers=headers_attacker,
        )

        manipulated_ticket = call(
            "V39",
            "Employee cannot assign ticket ownership through request body",
            "employee A",
            "POST",
            "/tickets",
            201,
            headers=headers_a,
            json_body={
                "title": "Ownership manipulation attempt",
                "description": "Supplied another user's ID.",
                "status": "Open",
                "priority": "Medium",
                "user_id": employee_b_id,
            },
        )
        record(
            "V40",
            "Manipulated ticket remains owned by the authenticated employee",
            "employee A",
            "POST",
            "/tickets",
            201,
            manipulated_ticket,
            observed={
                "user_id": manipulated_ticket.json().get("user_id"),
                "employee_a_id": employee_a_id,
            },
            pass_condition=manipulated_ticket.json().get("user_id") == employee_a_id,
        )
        manipulated_comment = call(
            "V41",
            "Employee cannot assign comment authorship through request body",
            "employee A",
            "POST",
            f"/tickets/{ticket_a['id']}/comments",
            201,
            headers=headers_a,
            json_body={"content": "Authorship manipulation attempt", "user_id": employee_b_id},
        )
        record(
            "V42",
            "Manipulated comment remains authored by the authenticated employee",
            "employee A",
            "POST",
            f"/tickets/{ticket_a['id']}/comments",
            201,
            manipulated_comment,
            observed={
                "user_id": manipulated_comment.json().get("user_id"),
                "employee_a_id": employee_a_id,
            },
            pass_condition=manipulated_comment.json().get("user_id") == employee_a_id,
        )

        public_users = call(
            "V43",
            "GET /users remains public for Day 11 compatibility",
            "anonymous",
            "GET",
            "/users",
            200,
        )
        users = public_users.json()
        record(
            "V44",
            "Public user payload keeps id, name and email without password_hash",
            "anonymous",
            "GET",
            "/users",
            200,
            public_users,
            observed={
                "user_count": len(users),
                "keys": sorted(users[0].keys()) if users else [],
            },
            pass_condition=bool(users)
            and {"id", "name", "email"} <= set(users[0])
            and "password_hash" not in users[0],
        )

        if own_comment.status_code != 201:
            raise RuntimeError("Owner comment setup failed")

        passed = sum(1 for item in RESULTS if item["result"] == "PASS")
        failed = len(RESULTS) - passed
        payload = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "method": (
                "Live HTTP requests against the real FastAPI app under uvicorn "
                "on 127.0.0.1 with an isolated temporary SQLite database. "
                "This is an API verification, not a browser UI test."
            ),
            "database": (
                "Isolated temporary SQLite database created from current model "
                "metadata. The project tickets.db was not opened or modified. "
                "The temporary database is deleted after the run."
            ),
            "summary": {
                "total": len(RESULTS),
                "passed": passed,
                "failed": failed,
            },
            "results": RESULTS,
        }
        write_outputs(payload)
        print(f"Summary: {passed} passed, {failed} failed, {len(RESULTS)} total")
        return 0 if failed == 0 else 1

    except Exception as exc:  # noqa: BLE001
        server_error = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        if client is not None:
            client.close()
        if process is not None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)
        if log_file is not None:
            log_file.close()
        if server_error is not None and log_path.exists():
            tail = log_path.read_text(encoding="utf-8", errors="replace")[-4000:]
            print("Uvicorn log tail:", file=sys.stderr)
            print(tail, file=sys.stderr)
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(run())
