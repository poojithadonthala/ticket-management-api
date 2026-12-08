# Day 12 Manual RBAC Verification

## Status

| Check layer | Result | Scope |
|---|---|---|
| Automated pytest suite, post-fix | **33 passed** | In-memory database plus migration-compatibility regression tests |
| Live API verification, isolated temporary database | **44 / 44 PASS** | Real FastAPI app under uvicorn; synthetic users only |
| Live API verification, migrated `tickets.db` copy, post-fix | **9 / 9 PASS** | Temporary read-only copy of the migrated database |
| Browser UI verification | **Not performed** | No screenshot is claimed |

The approved Option 1 fix aligns the SQLAlchemy role mapping with the lowercase
values already stored by migration `0003`. Existing migrated users can now log in,
`GET /users` works, and authenticated ticket access works against a temporary copy
of the migrated database.

No migration was run. The original `tickets.db` was not modified. No dependency or
Day 11 file was changed.

## Measurement method

### Automated integration tests

- Command: `.\.venv\Scripts\python.exe -m pytest`
- Secret: generated at runtime; not printed or saved.
- Test database: in-memory SQLite created from current model metadata.
- Result: **33 passed, 1 warning** (Starlette/httpx deprecation).
- Evidence: `pytest-after-fix.txt`.

### Migration-compatibility regression tests

- File: `tests/test_migration_compat.py`.
- Method: creates a `users` table matching the migration `0003` shape
  (`role VARCHAR(20) DEFAULT 'employee' NOT NULL`), inserts an existing-style
  lowercase `employee` row directly with SQL, then loads it through the ORM.
- Assertions:
  - the row loads successfully;
  - `user.role is UserRole.EMPLOYEE`;
  - `user.role.value == "employee"`;
  - ORM writes store lowercase `employee`/`agent` values.
- Result: **2 passed**.
- Evidence: `pytest-migration-compat-after-fix.txt`.
- Limitation: this reproduces the migration-created schema rather than executing
  Alembic again. Re-running migrations was explicitly out of scope.

### Live API verification, isolated temporary database

- Application: the real `app.main:app` under uvicorn, bound to `127.0.0.1` on an
  ephemeral port.
- Database: temporary SQLite file created from current model metadata. The project
  `tickets.db` was **not opened or modified**. The temporary database was deleted
  after the run.
- Accounts: synthetic `employee-a@example.test`, `employee-b@example.test`,
  `agent@example.test`, and `attacker@example.test`.
- Agent promotion: performed only in the temporary database by setting the stored
  role to lowercase `agent`, matching the migrated-database representation. No
  project user was promoted.
- Credentials: synthetic password and JWT secret generated at runtime. Tokens,
  passwords, secrets, and password hashes were not printed or saved.
- Nature: real HTTP requests against a running API. This is **not** a browser UI
  check and is not described as one.
- Result: **44 / 44 PASS**.
- Evidence:
  - `manual-rbac-verification-output.json`
  - `manual-rbac-verification-output.txt`
  - `live_verification.py`

### Live API verification, migrated database copy, post-fix

- Source: `tickets.db` (already at `0003_user_role`; read-only baseline recorded in
  `db-baseline.txt`).
- Method: copied to a temporary directory, then the copy was used as `DATABASE_URL`
  for the real app under uvicorn. A known synthetic password hash was installed only
  in the temporary copy so an existing migrated user could log in. The original file
  was never opened for writing.
- Result: **9 / 9 PASS**.
- Checks:
  - `GET /health` → `200`;
  - existing user still has raw role `employee`;
  - existing-user login → `200`;
  - public `GET /users` → `200`, six users, `{id, name, email}`;
  - authenticated ticket list → `200`;
  - existing employee ticket list remains owner-scoped;
  - existing user reads own migrated ticket → `200`;
  - existing user is denied another user's ticket → `403`.
- Evidence:
  - `existing-db-after-fix-output.json`
  - `existing-db-after-fix-output.txt`
  - `existing_db_after_fix_verification.py`

### Historical pre-fix defect check

Before the approved fix, the same migrated-copy method confirmed a blocker. The
evidence is retained for traceability:

- `GET /health` → `200`;
- ORM read of an existing user → `LookupError`;
- existing-user login → `500`;
- `GET /users` → `500`;
- authenticated ticket access → `500`.

Evidence:

- `existing-db-role-defect-output.json`
- `existing-db-role-defect-output.txt`
- `existing_db_defect_check.py`

## Live scenario results (isolated temporary database)

All 44 live checks passed. The full request/expected/actual table is in
`manual-rbac-verification-output.txt` and is reproduced in
`authorization-test-matrix.md`. Summary by requirement:

| Requirement | Live checks | Expected | Actual | Result |
|---|---|---|---|---|
| Unauthenticated ticket and comment access | V01–V06 | `401` | `401` | PASS |
| Employee reads own ticket | V11 | `200` | `200` | PASS |
| Employee denied another employee's ticket | V12–V15 | `403` | `403` | PASS |
| Denied delete leaves ticket intact | V16 | `200` after denial | `200` | PASS |
| Employee comment create/list on own ticket | V17–V18 | `201` / `200` | `201` / `200` | PASS |
| Employee denied another employee's comments | V19–V20 | `403` | `403` | PASS |
| Employee ticket list is owner-scoped | V21–V22 | `200`, own IDs only | Own IDs only | PASS |
| Agent reads another employee's ticket | V23 | `200` | `200` | PASS |
| Agent list includes employee tickets | V24 | `200` | `200` | PASS |
| Agent creates a ticket | V25–V26 | `201`, owner = agent | `201`, owner = agent | PASS |
| Agent updates an employee ticket | V27–V29 | `200`, owner unchanged | `200`, owner unchanged | PASS |
| Agent comments on an employee ticket | V30–V32 | `201`, author = agent; list `200` | `201`; `200` | PASS |
| Agent deletes an employee ticket | V33–V34 | `204`, then `404` | `204`, then `404` | PASS |
| Missing ticket returns 404 | V35–V37 | `404` | `404` | PASS |
| Self-promotion attempt remains employee | V10, V38 | `201`; stored role `employee`; other ticket `403` | Stored `employee`; `403` | PASS |
| `user_id` manipulation cannot change ownership/authorship | V39–V42 | Authenticated user retained | Authenticated user retained | PASS |
| `GET /users` remains public for Day 11 | V43–V44 | `200`, `{id,name,email}` | `200`, no `password_hash` | PASS |

## Defect and resolution

### Role enum/database representation mismatch

- **Observed raw values in migrated database:** six users, all with role
  `employee` (lowercase).
- **Original mapping:** `SAEnum(UserRole, native_enum=False)` without
  `values_callable`, so SQLAlchemy expected the enum names `EMPLOYEE`/`AGENT`.
- **Observed pre-fix ORM failure:**
  `LookupError: 'employee' is not among the defined enum values. Enum name:
  userrole. Possible values: EMPLOYEE, AGENT`
- **Root cause:** migration `0003_user_role` added `role` as a plain
  `VARCHAR(20)` with `server_default="employee"`, while the pre-fix model
  stored/read Python enum names. Existing rows were never normalized.
- **Why the original automated tests missed it:** test schemas were created from
  current model metadata, so test users were stored as `EMPLOYEE`/`AGENT`; no test
  seeded or copied migration-created rows.

### Approved fix applied

1. `app/models.py`: added
   `values_callable=lambda enum_type: [member.value for member in enum_type]` to
   `User.role`. The ORM now persists and reads lowercase `employee`/`agent`,
   matching the existing rows and the migration default. No data migration was
   needed.
2. `tests/test_migration_compat.py`: added regression coverage for the
   migration-created table shape and lowercase role values.
3. The isolated live verification was updated to promote its synthetic agent with
   lowercase `agent`, matching the migrated representation.

### Post-fix result

- Automated suite: **33 passed**.
- Migration-compatibility regression tests: **2 passed**.
- Migrated database copy: **9 / 9 passed**.
- Original `tickets.db`: unchanged.

## Checks completed

- Automated integration suite after the fix.
- Migration-created schema regression test with lowercase `employee`.
- Live API authorization matrix on an isolated temporary database.
- Unauthenticated `401` behavior.
- Employee own/other ticket and comment behavior.
- Agent read/list/create/update/delete/comment behavior.
- Self-promotion and `user_id` manipulation attempts.
- Missing-ticket `404` behavior and problem+json content type.
- Public `/users` compatibility on the isolated database.
- Existing-user login, public `GET /users`, and authenticated ticket access on a
  temporary copy of the migrated database.
- Owner-scoped employee listing and cross-user `403` denial on migrated data.

## Checks not completed

- Browser UI verification and screenshots. None are claimed.
- Live checks against the original `tickets.db` itself. All live checks used
  temporary copies so the original file remained untouched.
- A fresh Alembic migration run. Re-running migrations was explicitly prohibited and
  was not needed for this fix.

## Safety notes

- The project `tickets.db` was not modified by these checks.
- No database migration was run.
- Only the approved model mapping and regression test were added after approval.
- No dependency was changed.
- No Day 11 file was modified.
- No commit or push was made.
- No secret, JWT, password, or password hash appears in the evidence output.
