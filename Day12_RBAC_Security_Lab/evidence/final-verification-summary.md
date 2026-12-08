# Day 12 Final Verification Summary

## Baseline verified read-only

| Item | Observed |
|---|---|
| Alembic revision | `0003_user_role` |
| Users | 6 |
| Raw user roles | `employee` × 6 |
| Tickets | 8 |
| Comments | 7 |
| `users` columns | `id, name, email, password_hash, role` |
| Original database SHA256 | `e5bb75285700a10ab0fc6fb23beb7d6dd0bedc8bb803a3098f3cf30b4802d651` |

The project database was read-only for inspection. Verification ran against an
in-memory database, an isolated temporary database, and a temporary copy of
`tickets.db`. The original database file was not modified. The baseline is recorded
in `db-baseline.txt`.

## Results

| Layer | Result |
|---|---|
| Automated pytest suite, post-fix | **33 passed, 1 warning** |
| Migration-compatibility regression tests | **2 passed** |
| Live API RBAC checks, isolated temporary database | **44 / 44 passed** |
| Live API checks, migrated `tickets.db` copy, post-fix | **9 / 9 passed** |
| Historical pre-fix migrated-copy check | **4 failed, 1 passed** (retained as defect evidence) |
| Browser UI checks | **Not performed; no screenshots claimed** |

## Completed checks

- Unauthenticated ticket and comment requests return `401`.
- Employee can read and comment on their own ticket.
- Employee cannot read, update, delete, or comment on another employee's ticket
  (`403`).
- Employee ticket lists contain only their own tickets.
- Agent can read, list, create, update, and delete tickets, including employee-owned
  tickets.
- Agent can create and list comments on employee tickets.
- Agent-created tickets are owned by the agent; agent updates do not transfer
  ownership.
- Registration with a supplied `role: agent` still stores an employee role and
  cannot read another employee's ticket.
- Supplied `user_id` values cannot change ticket ownership or comment authorship.
- Missing tickets return `404` with `application/problem+json`.
- `GET /users` remains public and exposes only `id`, `name`, and `email` on an
  isolated database.
- On a temporary copy of the migrated database: existing lowercase `employee` roles
  load, existing-user login returns `200`, `GET /users` returns `200`, authenticated
  ticket access returns `200`, owner scope is preserved, and cross-user ticket access
  returns `403`.

## Defect resolved

The migrated database stored role values as lowercase `employee`, while the original
`SAEnum(UserRole)` mapping expected `EMPLOYEE`/`AGENT`. Loading an existing user
raised `LookupError`. Before the fix, on a temporary copy of `tickets.db`:

- `GET /health` → `200`
- `POST /token` for an existing user → `500`
- `GET /users` → `500`
- `GET /tickets` with a validly signed token for an existing user → `500`
- ORM read of an existing user → `LookupError`

The approved Option 1 fix added `values_callable` to `User.role`, aligning the ORM
with the lowercase database values. No new migration was run and no database data
was changed. A regression test now reproduces the migration-created schema and
verifies a lowercase `employee` row loads as `UserRole.EMPLOYEE`.

Post-fix evidence:

- `existing-db-after-fix-output.json`
- `existing-db-after-fix-output.txt`
- `existing_db_after_fix_verification.py`
- `pytest-after-fix.txt`
- `pytest-migration-compat-after-fix.txt`

Historical pre-fix evidence is retained in:

- `existing-db-role-defect-output.json`
- `existing-db-role-defect-output.txt`
- `existing_db_defect_check.py`

## Not completed

- Day 11 browser/UI verification or screenshots.
- Live checks against the original `tickets.db` itself; all live checks used
  temporary copies to keep the original untouched.
- A fresh Alembic migration run; re-running migrations was explicitly prohibited and
  was not needed for this fix.

## Safety statement

- No migration was run.
- `tickets.db` was not changed or deleted; its SHA256 matches the recorded baseline.
- Day 11 files were not modified.
- No dependency was changed.
- No commit or push was made.
- No secret, JWT, password, or password hash is included in the evidence.
