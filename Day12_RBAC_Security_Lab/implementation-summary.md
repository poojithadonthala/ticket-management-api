# Day 12 RBAC Security Lab — Implementation Summary

## Scope and current state

This lab implements role-based access control, login rate limiting, and a
proportionate password-policy improvement without changing the Day 11 frontend.

The database is now at revision `0003_user_role` and contains 6 users, 8 tickets,
and 7 comments. All 6 existing users have the raw role value `employee`.

A final live verification against a temporary copy of the migrated database found a
confirmed blocker: the migration stored lowercase `employee`, while the SQLAlchemy
model expected the enum names `EMPLOYEE`/`AGENT`. Existing users could not be loaded.
The approved fix was then applied: `User.role` now uses `values_callable` so it
persists and reads the lowercase values (`employee`, `agent`) already present in the
database. No new migration was required. See `evidence/manual-rbac-verification.md`
and `evidence/existing-db-after-fix-output.json`.

No migration was run. No dependency, Day 11 file, or database file was changed.
No commit or push was made.

## Roles

- `employee` — intended default role for existing users and new registrations.
- `agent` — trusted database role with full ticket and comment access.
- No public endpoint accepts or assigns a role.
- Registration explicitly stores `UserRole.EMPLOYEE`.
- Test agents are promoted only through a test/temporary database session.

### Representation alignment (resolved)

Migration `0003_user_role` added a plain `VARCHAR(20)` with
`server_default="employee"`, and the six existing rows contain lowercase
`employee`. The original `User.role` mapping used
`SAEnum(UserRole, native_enum=False)` without `values_callable`, so SQLAlchemy
expected the enum names `EMPLOYEE` and `AGENT`. Reading those rows raised:

```text
LookupError: 'employee' is not among the defined enum values.
Enum name: userrole. Possible values: EMPLOYEE, AGENT
```

The approved Option 1 fix adds
`values_callable=lambda enum_type: [member.value for member in enum_type]` to the
enum mapping. The model now stores and loads `employee`/`agent`, matching the
migration-created database. No data migration was needed.

## Authorization rules (verified on an isolated database)

| Actor | Ticket list | Ticket read/write/delete | Comments |
|---|---|---|---|
| Unauthenticated | `401` | `401` | `401` |
| Employee, owner | Own tickets only | Allowed | Allowed |
| Employee, not owner | Hidden from list | `403` | `403` |
| Agent | All tickets | Allowed | Allowed |
| Missing ticket | n/a | `404` | `404` |

`GET /users` remains public and unchanged because the Day 11 frontend calls it
without an `Authorization` header and expects `{id, name, email}`. After the fix it
returns `200` against a temporary copy of the migrated database.

## Changed files

### Modified

- `app/models.py`
  - Added `UserRole` enum (`employee`, `agent`).
  - Added non-null `User.role` defaulting to `UserRole.EMPLOYEE`.
  - Added `values_callable` so the database representation is `employee`/`agent`,
    matching the existing migrated rows and the migration default.
- `app/main.py`
  - Registration explicitly assigns `UserRole.EMPLOYEE`.
  - Added login rate-limit integration.
  - Replaced ownership-only ticket lookup with role-aware accessible-ticket lookup.
  - Scoped ticket lists by owner for employees; agents see all tickets.
  - Applied role-aware access to ticket reads, updates, deletes, and comments.
  - Preserved `401` for unauthenticated requests, `403` for denied employee access,
    and `404` for missing resources.
- `app/schemas.py`
  - Raised password minimum length from 8 to 12.
  - Added a small common-password denylist.
- `tests/conftest.py`
  - Exposed an in-memory database session factory for trusted test setup.
  - Reset the login limiter between tests.
- `tests/test_api.py`
  - Updated existing tests for the new password policy and authentication flow.

### Added

- `migrations/versions/0003_user_role.py`
  - Adds `users.role` with server default `employee`.
  - Existing users and tickets are preserved.
  - Downgrade removes only the new column.
  - **This migration is the source of the lowercase role values.**
- `app/rate_limit.py`
  - Standard-library, in-memory login limiter.
  - Five failed attempts per email per five minutes by default.
  - Thirty failed attempts per IP per five minutes by default.
  - Returns `429` with `Retry-After`.
  - Resets the email counter after a successful login.
- `tests/test_rbac.py`
  - Employee/agent authorization matrix and manipulation tests.
- `tests/test_auth_security.py`
  - Password policy, rate limiting, and JWT tamper/expiry regression tests.
- `tests/test_migration_compat.py`
  - Reproduces the migration `0003` users-table shape (plain `VARCHAR(20)` role with
    default `employee`).
  - Inserts a lowercase `employee` row and verifies the ORM loads it as
    `UserRole.EMPLOYEE`.
  - Verifies ORM writes store lowercase `employee`/`agent` values.
- `Day12_RBAC_Security_Lab/**`
  - Evidence, matrix, threat assessment, scan reports, and live verification scripts.

### Not modified

- `D:\FullStack\Day11\**` — read-only audit only.
- `tickets.db` — not changed or deleted during final verification.
- Dependency manifests — no dependency changes were needed.
- `openapi.json` — left unchanged; it is already stale relative to the current app.
- Existing `Day12_AI_Security_Evidence` folder — untouched.

## Security decisions and limitations

### Preserved controls

- Argon2 password hashing through `pwdlib.PasswordHash.recommended()` remains in use.
- JWT verification remains unchanged:
  - required `SECRET_KEY`
  - `HS256`
  - explicit algorithm list in `jwt.decode`
  - 30-minute expiry
  - database user lookup on each request
- Existing generic login error message avoids user enumeration through `/token`.
- Pydantic validation and SQLAlchemy ORM parameterization remain in place.

### Login rate limiter limitation

The limiter is process-local and uses in-memory state. It is suitable for this
single-process lab. A multi-worker or multi-instance deployment should use a shared
store such as Redis or a gateway-level rate limiter.

The limiter uses `request.client.host` and does not trust `X-Forwarded-For` by
default. Production deployments behind a proxy should configure trusted proxy
handling deliberately.

### Password policy

The policy now requires at least 12 characters and rejects a small local list of
common passwords. This is a proportionate improvement, not a full breached-password
corpus. A production deployment should consider an offline breached-password database
or a privacy-preserving breached-password check.

### Accepted residual risk

`GET /users` remains unauthenticated to preserve Day 11 compatibility. It exposes
user IDs, names, and email addresses. This is documented as an accepted lab risk.
It does not expose password hashes.

## Verification performed

- Full test suite after the fix: **33 passed**, 1 Starlette/httpx deprecation
  warning. Evidence: `evidence/pytest-after-fix.txt`.
- Migration-compatibility regression tests: **2 passed**. Evidence:
  `evidence/pytest-migration-compat-after-fix.txt`.
- Alembic head: `0003_user_role`.
- Current database revision: `0003_user_role`.
- Read-only baseline: 6 users, 8 tickets, 7 comments; all six users raw `employee`.
- Live API RBAC checks on isolated temporary database: **44 / 44 passed**.
- Live API checks on a temporary copy of the migrated database after the fix:
  **9 / 9 passed**.
  - `GET /health`: `200`
  - existing user with lowercase `employee` role loads: pass
  - existing-user login: `200`
  - `GET /users`: `200`, six users, `{id, name, email}`
  - authenticated ticket list: `200`
  - existing employee list remains owner-scoped
  - existing user reads own ticket: `200`
  - existing user is denied another user's ticket: `403`
- Historical pre-fix check (temporary database copy): existing-user login,
  `GET /users`, and authenticated ticket access returned `500` with the role
  `LookupError`. This is retained as evidence of the defect.
- Bandit after changes: no medium or high findings.
  - App-only scan: one low-severity B105 false positive (`token_type: "bearer"`).
  - Full scan including tests: low-severity `assert`/test-password findings only.
- `pip-audit` on lock file and installed environment: no known vulnerabilities.
- `npm audit` on Day 11 manifest: no vulnerabilities.

## Remaining follow-up

1. Browser UI verification and screenshots were not performed; none are claimed.
2. The regression test reproduces the migration-created table shape rather than
   executing Alembic. No migration is needed for the applied fix.
3. Re-run pytest and the live verification procedure after any future schema or
   model change.
