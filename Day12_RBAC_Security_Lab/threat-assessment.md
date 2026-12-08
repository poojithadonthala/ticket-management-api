# Threat Assessment and Register

## Method

- Reconnaissance was performed by reading the existing application, migrations,
  tests, schemas, dependency files, and the Day 11 frontend API client.
- No vulnerabilities were invented. Findings are labeled as confirmed weakness,
  potential risk, protected condition, or accepted risk.
- No scan findings were suppressed.
- No dependency was upgraded or changed.

## Scan summary

| Scan | Before | After | Notes |
|---|---|---|---|
| Bandit, full project including tests | 40 Low, 0 Medium, 0 High | 117 Low, 0 Medium, 0 High | The increase is from new test code (`assert`, test passwords) plus one app B105 false positive. |
| Bandit, app/migrations/seed only | Supplied root report: “No issues identified” with ambiguous Low metric | 1 Low, 0 Medium, 0 High | Low finding is B105 on `"token_type": "bearer"`; not a secret. |
| `pip-audit` lock file | No known vulnerabilities | No known vulnerabilities | `requirements-lock-day12.txt`. |
| `pip-audit` installed environment | No known vulnerabilities | No known vulnerabilities | `.venv\Lib\site-packages`. |
| `npm audit` Day 11 | 0 vulnerabilities | 0 vulnerabilities | Read-only; frontend files not modified. |

Reports are stored under `Day12_RBAC_Security_Lab/before/` and
`Day12_RBAC_Security_Lab/after/`.

---

## T-01 — Broken Access Control / IDOR on tickets and comments

- **Threat category:** Broken access control / IDOR.
- **Affected:** `GET/POST /tickets`, `GET/PUT/PATCH/DELETE /tickets/{ticket_id}`,
  `GET/POST /tickets/{ticket_id}/comments`; `app/main.py`.
- **Evidence:** Before implementation, ticket access used an ownership check only.
  There was no agent role, no list scoping by role, and no differentiated agent
  behavior. The listed endpoints did enforce owner identity and returned `403`
  for cross-user access, which is a strong starting control.
- **Classification:** **Mitigated confirmed control after implementation.**
  The prior owner-only behavior was not an IDOR for employees, but the required
  employee/agent model did not exist.
- **Severity:** Before: High impact if ownership checks were bypassed. After:
  Low residual for covered endpoints.
- **Impact if absent:** Employees could read or modify other employees' tickets and
  comments; agents could not perform their intended support role.
- **Existing protection:** `get_owned_ticket` checked `ticket.user_id` against the
  authenticated user and tests covered cross-user read/patch/comment access.
- **Mitigation implemented:**
  - Centralized `get_accessible_ticket`.
  - Employees are restricted to their own tickets.
  - Agents can access all tickets and comments.
  - `GET /tickets` is owner-scoped for employees and unscoped for agents.
  - Comment author and ticket ownership cannot be supplied by the client.
  - `401`, `403`, and `404` behavior is preserved.
- **Verification:** `tests/test_rbac.py` covers employee own/other, agent any,
  missing tickets, comment access, delete denial, and manipulation attempts.
  Matrix: `authorization-test-matrix.md`.

## T-02 — Privilege escalation and self-promotion

- **Threat category:** Privilege escalation.
- **Affected:** `app/models.py`, `app/main.py` registration, `app/schemas.py`.
- **Evidence:** `User` previously had no role. A request body containing
  `"role": "agent"` is not part of `UserCreate`; Pydantic ignores unknown fields.
  Registration now explicitly stores `UserRole.EMPLOYEE`.
- **Classification:** **Mitigated confirmed control after implementation.**
- **Severity:** Before: Medium potential (no role boundary existed). After: Low
  residual because no API can assign a role.
- **Impact if absent:** Any user could become an agent by sending a crafted field,
  gaining access to all tickets.
- **Existing protection:** No role field existed, so self-promotion was not possible
  in the old model; however, there was also no way to define trusted agents.
- **Mitigation implemented:**
  - Role is a trusted database column.
  - Registration ignores client-supplied role data and explicitly sets employee.
  - No role-assignment endpoint exists.
  - Tests promote agents only through the test database session.
- **Verification:** `test_registration_cannot_assign_agent_role` verifies the stored
  role is `employee` and cross-user ticket access remains `403`.
  `test_user_id_manipulation_does_not_change_ticket_or_comment_owner` verifies
  `user_id` cannot transfer ticket ownership or comment authorship.

## T-03 — Credential attacks and authentication weaknesses

- **Threat category:** Credential attacks.
- **Affected:** `POST /token`, `app/schemas.py` registration password policy.
- **Evidence:** Before implementation, login had no rate limit or lockout. The
  password policy required only 8 characters. The login error message was already
  generic (“Incorrect email or password”), and Argon2 hashing was already in use.
- **Classification:** **Confirmed missing control; mitigated in this lab.**
  Rate limiting is now implemented at the application level.
- **Severity:** Before: Medium. After: Low residual in this single-process lab;
  production still needs shared limiting.
- **Impact if absent:** Password guessing and credential stuffing could succeed at
  volume, leading to account takeover.
- **Existing protection:** Argon2 hashing, generic `401` message, 30-minute JWT.
- **Mitigation implemented:**
  - Five failed attempts per email per five minutes.
  - Thirty failed attempts per IP per five minutes.
  - `429` with `Retry-After`.
  - Successful login resets the email failure counter.
  - Password minimum raised to 12 characters.
  - Small common-password denylist added.
- **Residual risk:** The limiter is in-memory and process-local. Use Redis or a
  gateway limiter for multi-worker production. The denylist is small; a breached
  password corpus is optional production hardening.
- **Verification:** `tests/test_auth_security.py` covers `401`, `429`, reset behavior,
  short password rejection, common password rejection, and accepted strong password.

## T-04 — JWT theft, secret compromise, and token validation

- **Threat category:** JWT theft / secret exposure.
- **Affected:** `app/auth.py`, `POST /token`, `app/main.py` login response.
- **Evidence:** `SECRET_KEY` is required from the environment and is not hardcoded.
  Tokens use `HS256`, include `sub`, `iat`, and `exp`, and expire after 30 minutes.
  `jwt.decode` pins the algorithm list. The user is re-read from the database on
  every request. Tokens are returned in the JSON response as `access_token`.
- **Classification:** **Protected condition with residual potential risks.**
  No secret or token is exposed in the repository or scan output.
- **Severity:** Medium residual for token theft/revocation; High impact only if a
  weak or leaked secret allows forgery.
- **Impact if compromised:** An attacker with the secret could forge tokens for any
  user ID. A stolen token is valid until expiry because there is no revocation list.
- **Existing protection:**
  - Environment-required secret.
  - Algorithm pinning prevents algorithm-confusion.
  - Missing `sub` and unknown users return `401`.
  - Short expiry.
  - Tampered and expired tokens are rejected.
- **Mitigation implemented:** None required for the lab; JWT behavior was preserved.
- **Optional production hardening:** Enforce minimum secret entropy/length at startup,
  add `iss`/`aud` claims, and add a revocation or refresh-token strategy. Document
  client-side token storage to avoid XSS theft.
- **Verification:** `test_tampered_and_expired_jwts_are_rejected`; existing login tests.

## T-05 — Vulnerable dependencies and software-supply-chain risk

- **Threat category:** Vulnerable dependencies / supply chain.
- **Affected:** `requirements.txt`, `requirements-lock-day12.txt`,
  `pyproject.toml`, Day 11 `package.json`/`package-lock.json`.
- **Evidence:** Dependency ranges exist in `requirements.txt` and `pyproject.toml`;
  a pinned lock file exists. `pip-audit` found no known vulnerabilities in the lock
  or installed environment. `npm audit` found zero vulnerabilities.
- **Classification:** **No confirmed vulnerable dependency at this checkpoint.**
  Residual process risk remains because lock files can drift and future advisories
  can appear.
- **Severity:** Low at this checkpoint; unknown if future CVEs are published.
- **Impact if a vulnerable dependency is later introduced:** Depends on the package;
  could range from denial of service to authentication or parsing flaws.
- **Existing protection:** Pinned lock file; no blind upgrades; audit reports stored.
- **Mitigation:** Keep dependency auditing in CI, install from the lock file in
  deployments, and review advisories for FastAPI/Starlette/PyJWT/Pydantic/pwdlib/
  argon2-cffi. Do not upgrade without reviewing release notes.
- **Verification:** Before/after `pip-audit` and `npm audit` reports.

## T-06 — Public user directory (`GET /users`)

- **Threat category:** Broken access control / information disclosure.
- **Affected:** `app/main.py` `list_users`; `app/schemas.py` `UserRead`.
- **Evidence:** The endpoint has no authentication and returns paginated
  `{id, name, email}` records. The Day 11 frontend calls
  `/users?skip=0&limit=100` from a request helper that does not attach an
  `Authorization` header. It expects only `id`, `name`, and `email`.
- **Classification:** **Accepted risk for frontend compatibility.** Not changed.
- **Severity:** Low–Medium; enables user/email enumeration.
- **Impact:** Reconnaissance for phishing or credential stuffing. Password hashes
  are not exposed.
- **Existing protection:** No password hash in `UserRead`; pagination bounds.
- **Mitigation:** Documented accepted risk. Optional future mitigation is to require
  authentication or restrict the endpoint, coordinated with a frontend update.
- **Verification:** `test_get_users_remains_public_for_day11_frontend`.

## T-07 — SQL injection

- **Threat category:** Injection.
- **Affected:** `app/main.py`, `app/models.py`, `migrations/**`.
- **Evidence:** Data access uses SQLAlchemy ORM `select()` and `db.get()` with bound
  parameters. No raw SQL strings are built from request input. Migrations use
  Alembic operations.
- **Classification:** **Protected condition.**
- **Severity:** None identified.
- **Impact if absent:** Data disclosure or modification. Not observed here.
- **Existing protection:** ORM parameter binding and typed schemas.
- **Mitigation:** Keep avoiding raw SQL; use bound parameters if raw SQL is ever added.
- **Verification:** Code review; input-validation tests; safe manual payloads such as
  `' OR '1'='1` should be treated as data.

## T-08 — Unsafe input handling and stored XSS

- **Threat category:** Unsafe input handling.
- **Affected:** `app/schemas.py`; ticket/comment fields returned as JSON.
- **Evidence:** Pydantic validates length, type, enums, and email pattern. Free-text
  ticket and comment content is stored as provided and returned as JSON. The API does
  not render HTML. A consuming frontend that injects the text as HTML would create
  a client-side XSS risk.
- **Classification:** **Protected at the API validation layer; potential client-side
  risk remains outside this repository.**
- **Severity:** Low–Medium depending on client rendering.
- **Impact:** Script execution in a client if content is rendered unsafely.
- **Existing protection:** JSON responses, validation limits, no server-side HTML
  rendering.
- **Mitigation:** Ensure clients escape or sanitize rendered text; add a CSP in the
  frontend. Do not add rich-text support without sanitization.
- **Verification:** Submit markup as ticket/comment content and confirm it is stored
  and returned as data, not executed server-side.

## T-09 — Security misconfiguration and operational drift

- **Threat category:** Security misconfiguration.
- **Affected:** `app/main.py` CORS; FastAPI docs/OpenAPI defaults; `openapi.json`;
  nullable `password_hash`; seed users; in-memory rate limiter.
- **Evidence:**
  - CORS allows `http://localhost:5173` with credentials and wildcard methods/headers.
  - `/docs`, `/redoc`, and `/openapi.json` remain exposed by default.
  - `openapi.json` is stale relative to current routes (`/token`, `/register`).
  - `password_hash` remains nullable; seed users have no passwords and cannot log in.
  - Rate limiting is process-local.
- **Classification:** **Potential risks, not confirmed exploitable vulnerabilities.**
- **Severity:** Low–Medium depending on deployment.
- **Impact:** Information disclosure, contract confusion, unusable seed accounts,
  ineffective rate limiting across workers.
- **Existing protection:** CORS origin is specific to local development; structured
  errors do not return stack traces.
- **Mitigation:** Make CORS and docs environment-specific; regenerate `openapi.json`;
  decide whether seed accounts should be login-capable; move rate limiting to a shared
  store in production.
- **Verification:** Compare `openapi.json` with current routes; check CORS headers;
  inspect `/docs` availability; review seed users' login behavior.

## T-10 — Password hashing

- **Threat category:** Credential protection.
- **Affected:** `app/auth.py`, `app/models.py`, migration `0002`.
- **Evidence:** `pwdlib.PasswordHash.recommended()` is used for hashing and verification.
  `argon2-cffi` and `argon2-cffi-bindings` are present in the lock file. Passwords are
  not logged or returned.
- **Classification:** **Protected condition.**
- **Severity:** Positive control.
- **Impact if absent:** Mass credential compromise on database disclosure.
- **Existing protection:** Argon2-family hashing; no plaintext storage.
- **Mitigation:** Keep hashing library current through controlled audits; document
  parameters if policy requires.
- **Verification:** Register a user and confirm the stored value is a hash, not the
  password. Do not inspect production secrets.

---

## T-11 — Role enum/database representation mismatch (resolved)

- **Threat category:** Security misconfiguration / broken authentication and
  authorization.
- **Affected:** `migrations/versions/0003_user_role.py`, `app/models.py`,
  `tickets.db`.
- **Evidence:** The migrated database contains six users with raw role value
  `employee` (lowercase). Before the fix, `User.role` used
  `SAEnum(UserRole, native_enum=False)` without `values_callable`, so SQLAlchemy
  expected `EMPLOYEE`/`AGENT`. Reading an existing user raised
  `LookupError: 'employee' is not among the defined enum values`.
- **Live confirmation, pre-fix:** On a temporary copy of `tickets.db`,
  `GET /health` returned `200`, while existing-user `POST /token`, `GET /users`, and
  authenticated `GET /tickets` all returned `500`.
- **Classification:** **Confirmed defect — resolved.** This was a real blocker, not a
  theoretical risk.
- **Severity:** High before the fix. Existing users could not authenticate, and the
  Day 11 frontend's public user list returned `500`.
- **Impact if unfixed:** Denial of service for all migrated accounts and the Day 11
  user dropdown; RBAC could not be evaluated against the real data.
- **Existing protection:** The original automated suite missed it because test
  schemas were created from current model metadata and never loaded
  migration-created rows.
- **Mitigation applied (approved Option 1):** Added `values_callable` to `User.role`
  so the ORM persists and reads the existing lowercase `employee`/`agent` values.
  No new migration was run. Added `tests/test_migration_compat.py`, which
  reproduces the migration-created table shape, inserts a lowercase `employee`
  row, and verifies it loads as `UserRole.EMPLOYEE`.
- **Post-fix verification:** The full suite passed **33 tests**; the
  migration-compatibility tests passed **2 tests**; and **9 / 9** live checks passed
  against a temporary copy of the migrated database, including existing-user login,
  `GET /users`, authenticated ticket access, and cross-user `403` denial.
- **Verification evidence:** `evidence/existing-db-after-fix-output.json`,
  `evidence/pytest-after-fix.txt`, and `evidence/manual-rbac-verification.md`.
  The historical pre-fix failure is retained in
  `evidence/existing-db-role-defect-output.json`.

---

## Open critical/high findings

**None identified at this checkpoint.** T-11 is resolved and retained in the register
as a fixed high-severity defect.

The highest residual risks are conditional and documented:

1. JWT secret strength/rotation and token revocation are production-hardening items,
   not confirmed lab vulnerabilities.
2. The login limiter is process-local and needs a shared store for multi-worker use.
3. `GET /users` remains publicly readable for Day 11 compatibility.
