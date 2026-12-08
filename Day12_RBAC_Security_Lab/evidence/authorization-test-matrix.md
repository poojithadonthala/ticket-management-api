# Authorization Test Matrix

## Execution summary

| Layer | Database / schema | Result | Evidence |
|---|---|---|---|
| Automated pytest, post-fix | In-memory SQLite created from current ORM metadata | **33 passed** | `evidence/pytest-after-fix.txt` |
| Migration-compatibility regression tests | Migration-equivalent `users` DDL with lowercase role | **2 passed** | `evidence/pytest-migration-compat-after-fix.txt` |
| Live API, isolated temporary database | Temporary SQLite created from current ORM metadata | **44 / 44 PASS** | `evidence/manual-rbac-verification-output.json`, `evidence/manual-rbac-verification-output.txt` |
| Live API, migrated database copy, post-fix | Temporary copy of `tickets.db` at `0003_user_role` | **9 / 9 PASS** | `evidence/existing-db-after-fix-output.json`, `evidence/existing-db-after-fix-output.txt` |
| Historical pre-fix migrated copy | Temporary copy of `tickets.db` before the role-mapping fix | **4 FAIL, 1 PASS** | `evidence/existing-db-role-defect-output.json`, `evidence/existing-db-role-defect-output.txt` |

The approved fix aligns the ORM enum mapping with the lowercase values already stored
by migration `0003`. The historical pre-fix failure is retained as defect evidence;
the post-fix migrated-copy checks pass. No new migration was run.

## Automated integration matrix

Test database: in-memory SQLite created from current model metadata. The project
`tickets.db` is not used.

| ID | Endpoint | Actor / resource | Expected | Actual | Test evidence |
|---|---|---|---|---|---|
| A01 | `GET /tickets` | Unauthenticated | `401` | PASS (`401`) | `test_protected_endpoints_require_authentication` |
| A02 | `GET /tickets` | Employee, own tickets | `200`, own only | PASS | `test_employee_ticket_list_is_scoped_to_own_tickets` |
| A03 | `GET /tickets` | Agent | `200`, all tickets | PASS | `test_agent_can_access_all_tickets_and_comments` |
| A04 | `POST /tickets` | Unauthenticated | `401` | PASS (`401`) | `test_protected_endpoints_require_authentication` |
| A05 | `POST /tickets` | Employee | `201`, owner = authenticated user | PASS | `test_user_id_manipulation_does_not_change_ticket_or_comment_owner` |
| A06 | `POST /tickets` | Agent | `201`, owner = agent | PASS | `test_agent_can_access_all_tickets_and_comments` |
| A07 | `GET /tickets/{id}` | Unauthenticated | `401` | PASS (`401`) | `test_protected_endpoints_require_authentication` |
| A08 | `GET /tickets/{id}` | Employee, own ticket | `200` | PASS | `test_employee_cannot_access_another_users_ticket_or_comments` |
| A09 | `GET /tickets/{id}` | Employee, another user's ticket | `403` | PASS (`403`) | `test_employee_cannot_access_another_users_ticket_or_comments` |
| A10 | `GET /tickets/{id}` | Agent, any ticket | `200` | PASS | `test_agent_can_access_all_tickets_and_comments` |
| A11 | `GET /tickets/{id}` | Any authenticated, missing ID | `404` | PASS (`404`) | `test_agent_missing_ticket_returns_404` |
| A12 | `PUT /tickets/{id}` | Unauthenticated | `401` | PASS (`401`) | `test_protected_endpoints_require_authentication` |
| A13 | `PUT /tickets/{id}` | Employee, own ticket | `200` | PASS | `test_user_id_manipulation_does_not_change_ticket_or_comment_owner` |
| A14 | `PUT /tickets/{id}` | Employee, another user's ticket | `403` | PASS (`403`) | `test_employee_cannot_access_another_users_ticket_or_comments` |
| A15 | `PUT /tickets/{id}` | Agent, any ticket | `200` | PASS | `test_agent_can_access_all_tickets_and_comments` |
| A16 | `PATCH /tickets/{id}` | Unauthenticated | `401` | PASS (`401`) | `test_protected_endpoints_require_authentication` |
| A17 | `PATCH /tickets/{id}` | Employee, own ticket | `200` | PASS | `test_user_id_manipulation_does_not_change_ticket_or_comment_owner` |
| A18 | `PATCH /tickets/{id}` | Employee, another user's ticket | `403` | PASS (`403`) | `test_employee_cannot_access_another_users_ticket_or_comments` |
| A19 | `PATCH /tickets/{id}` | Agent, any ticket | `200` | PASS | `test_agent_can_access_all_tickets_and_comments` |
| A20 | `DELETE /tickets/{id}` | Unauthenticated | `401` | PASS (`401`) | `test_protected_endpoints_require_authentication` |
| A21 | `DELETE /tickets/{id}` | Employee, own ticket | `204` | PASS | `test_user_can_create_read_update_and_delete_own_ticket` |
| A22 | `DELETE /tickets/{id}` | Employee, another user's ticket | `403`; ticket remains | PASS | `test_employee_cannot_access_another_users_ticket_or_comments` |
| A23 | `DELETE /tickets/{id}` | Agent, any ticket | `204` | PASS | `test_agent_can_access_all_tickets_and_comments` |
| A24 | `GET /tickets/{id}/comments` | Unauthenticated | `401` | PASS (`401`) | `test_protected_endpoints_require_authentication` |
| A25 | `GET /tickets/{id}/comments` | Employee, own ticket | `200` | PASS | `test_employee_can_manage_comments_on_own_ticket` |
| A26 | `GET /tickets/{id}/comments` | Employee, another user's ticket | `403` | PASS (`403`) | `test_employee_cannot_access_another_users_ticket_or_comments` |
| A27 | `GET /tickets/{id}/comments` | Agent, any ticket | `200` | PASS | `test_agent_can_access_all_tickets_and_comments` |
| A28 | `POST /tickets/{id}/comments` | Unauthenticated | `401` | PASS (`401`) | `test_protected_endpoints_require_authentication` |
| A29 | `POST /tickets/{id}/comments` | Employee, own ticket | `201`, author = authenticated user | PASS | `test_user_id_manipulation_does_not_change_ticket_or_comment_owner` |
| A30 | `POST /tickets/{id}/comments` | Employee, another user's ticket | `403` | PASS (`403`) | `test_employee_cannot_access_another_users_ticket_or_comments` |
| A31 | `POST /tickets/{id}/comments` | Agent, any ticket | `201`, author = agent | PASS | `test_agent_can_access_all_tickets_and_comments` |
| A32 | `GET /users` | Unauthenticated, Day 11 compatibility | `200`, `{id, name, email}` | PASS on in-memory DB | `test_get_users_remains_public_for_day11_frontend` |

### Manipulation and escalation tests

| ID | Attack attempt | Expected | Actual | Test evidence |
|---|---|---|---|---|
| S01 | Register with `"role": "agent"` in request body | Stored role remains employee; no agent bypass | PASS | `test_registration_cannot_assign_agent_role` |
| S02 | Self-promotion attempt reads another employee's ticket | `403` | PASS (`403`) | `test_registration_cannot_assign_agent_role` |
| S03 | Create ticket with another user's `user_id` | `user_id` ignored; owner = authenticated user | PASS | `test_user_id_manipulation_does_not_change_ticket_or_comment_owner` |
| S04 | PATCH ticket with another user's `user_id` | Ownership unchanged | PASS | `test_user_id_manipulation_does_not_change_ticket_or_comment_owner` |
| S05 | PUT ticket with another user's `user_id` | Ownership unchanged | PASS | `test_user_id_manipulation_does_not_change_ticket_or_comment_owner` |
| S06 | Create comment with another user's `user_id` | Author = authenticated user | PASS | `test_user_id_manipulation_does_not_change_ticket_or_comment_owner` |

### Authentication and credential tests

| ID | Test | Expected | Actual | Test evidence |
|---|---|---|---|---|
| C01 | Invalid password | `401` | PASS (`401`) | `test_invalid_login_returns_401` |
| C02 | Five failed logins for one email, then another failed attempt | `429`, `Retry-After` | PASS | `test_login_rate_limit_blocks_repeated_failures` |
| C03 | Correct password while email is limited | `429` | PASS | `test_login_rate_limit_blocks_repeated_failures` |
| C04 | Successful login resets email failure counter | Later failures do not immediately block | PASS | `test_successful_login_resets_email_failure_counter` |
| C05 | 8-character password | `422` | PASS | `test_password_policy_rejects_short_and_common_passwords` |
| C06 | 12-character common password | `422` | PASS | `test_password_policy_rejects_short_and_common_passwords` |
| C07 | 12+ character non-common password | `201` | PASS | `test_password_policy_rejects_short_and_common_passwords` |
| C08 | Tampered JWT | `401` | PASS | `test_tampered_and_expired_jwts_are_rejected` |
| C09 | Expired JWT | `401` | PASS | `test_tampered_and_expired_jwts_are_rejected` |

## Live API matrix — isolated temporary database

Method: real FastAPI app under uvicorn on `127.0.0.1`, temporary SQLite database
created from current model metadata, synthetic accounts only. This is an API-level
check, not a browser UI check. The project `tickets.db` was not used.

| ID | Actor | Request | Expected | Actual | Result | Scenario |
|---|---|---|---|---|---|---|
| V01 | anonymous | `GET /tickets` | 401 | 401 | PASS | Unauthenticated ticket list |
| V02 | anonymous | `POST /tickets` | 401 | 401 | PASS | Unauthenticated ticket creation |
| V03 | anonymous | `PATCH /tickets/1` | 401 | 401 | PASS | Unauthenticated ticket update |
| V04 | anonymous | `DELETE /tickets/1` | 401 | 401 | PASS | Unauthenticated ticket delete |
| V05 | anonymous | `GET /tickets/1/comments` | 401 | 401 | PASS | Unauthenticated comment list |
| V06 | anonymous | `POST /tickets/1/comments` | 401 | 401 | PASS | Unauthenticated comment creation |
| V07 | employee A | `POST /register` | 201 | 201 | PASS | Register synthetic employee A |
| V08 | employee B | `POST /register` | 201 | 201 | PASS | Register synthetic employee B |
| V09 | agent | `POST /register` | 201 | 201 | PASS | Register synthetic agent candidate |
| V10 | attacker | `POST /register` | 201; stored role `employee` | 201; stored `employee` | PASS | Registration with role=agent cannot self-promote |
| V11 | employee A | `GET /tickets/1` | 200 | 200 | PASS | Employee A reads own ticket |
| V12 | employee B | `GET /tickets/1` | 403 | 403 | PASS | Employee B reads employee A's ticket |
| V13 | employee B | `PUT /tickets/1` | 403 | 403 | PASS | Employee B replaces employee A's ticket |
| V14 | employee B | `PATCH /tickets/1` | 403 | 403 | PASS | Employee B patches employee A's ticket |
| V15 | employee B | `DELETE /tickets/1` | 403 | 403 | PASS | Employee B deletes employee A's ticket |
| V16 | employee A | `GET /tickets/1` | 200 | 200 | PASS | Owner's ticket remains after denied delete |
| V17 | employee A | `POST /tickets/1/comments` | 201 | 201 | PASS | Employee A comments on own ticket |
| V18 | employee A | `GET /tickets/1/comments` | 200 | 200 | PASS | Employee A lists own ticket comments |
| V19 | employee B | `GET /tickets/1/comments` | 403 | 403 | PASS | Employee B lists employee A's comments |
| V20 | employee B | `POST /tickets/1/comments` | 403 | 403 | PASS | Employee B comments on employee A's ticket |
| V21 | employee A | `GET /tickets` | 200; own IDs only | 200; IDs 1, 3 | PASS | Employee A ticket list is owner-scoped |
| V22 | employee B | `GET /tickets` | 200; own ID only | 200; ID 2 | PASS | Employee B ticket list excludes employee A |
| V23 | agent | `GET /tickets/1` | 200 | 200 | PASS | Agent reads employee A's ticket |
| V24 | agent | `GET /tickets` | 200; all ticket IDs | 200; IDs 1, 2, 3 | PASS | Agent list includes employee tickets |
| V25 | agent | `POST /tickets` | 201 | 201 | PASS | Agent creates a ticket |
| V26 | agent | `GET /tickets/4` | 200; owner = agent | 200; owner = agent | PASS | Agent-created ticket ownership |
| V27 | agent | `PATCH /tickets/1` | 200 | 200 | PASS | Agent patches an employee ticket |
| V28 | agent | `PUT /tickets/1` | 200 | 200 | PASS | Agent replaces an employee ticket |
| V29 | agent | `GET /tickets/1` | 200; owner unchanged | 200; employee A | PASS | Agent replacement preserves ownership |
| V30 | agent | `POST /tickets/1/comments` | 201 | 201 | PASS | Agent comments on an employee ticket |
| V31 | agent | `POST /tickets/1/comments` | author = agent | author = agent | PASS | Agent comment authorship |
| V32 | agent | `GET /tickets/1/comments` | 200 | 200 | PASS | Agent lists employee ticket comments |
| V33 | agent | `DELETE /tickets/3` | 204 | 204 | PASS | Agent deletes an employee ticket |
| V34 | agent | `GET /tickets/3` | 404 | 404 | PASS | Deleted ticket returns 404 |
| V35 | employee A | `GET /tickets/999999` | 404 | 404 | PASS | Nonexistent ticket for employee |
| V36 | employee A | `GET /tickets/999999` | 404; problem+json | 404; problem+json | PASS | 404 response format |
| V37 | agent | `GET /tickets/999999` | 404 | 404 | PASS | Nonexistent ticket for agent |
| V38 | attacker | `GET /tickets/1` | 403 | 403 | PASS | Self-promotion attempt cannot read other ticket |
| V39 | employee A | `POST /tickets` with another `user_id` | 201 | 201 | PASS | Ownership manipulation attempt |
| V40 | employee A | `GET` created ticket | owner = employee A | owner = employee A | PASS | Ownership unchanged |
| V41 | employee A | `POST /tickets/1/comments` with another `user_id` | 201 | 201 | PASS | Authorship manipulation attempt |
| V42 | employee A | `GET` created comment | author = employee A | author = employee A | PASS | Authorship unchanged |
| V43 | anonymous | `GET /users` | 200 | 200 | PASS | Public `/users` compatibility |
| V44 | anonymous | `GET /users` | `{id,name,email}`, no `password_hash` | Keys `email,id,name` | PASS | Public user payload shape |

Full JSON/TXT evidence: `evidence/manual-rbac-verification-output.json` and
`evidence/manual-rbac-verification-output.txt`.

## Migrated database compatibility matrix, post-fix

Method: temporary copy of the migrated `tickets.db` (revision `0003_user_role`, six
users with raw role `employee`), app under uvicorn, original file untouched. A
synthetic password hash was installed only in the temporary copy so that an
existing migrated user could log in.

| ID | Check | Expected | Actual | Result |
|---|---|---|---|---|
| F01 | `GET /health` | 200 | 200 | PASS |
| F02 | Existing migrated user keeps lowercase `employee` role | `employee` | `employee` | PASS |
| F03 | `POST /token` for an existing user | 200 | 200 | PASS |
| F04 | `GET /users` (Day 11 dependency) | 200 | 200 | PASS |
| F05 | `GET /users` shape and count | 6 users; `{id,name,email}`; no hash | 6 users; `{email,id,name}` | PASS |
| F06 | `GET /tickets` authenticated as existing user | 200 | 200 | PASS |
| F07 | Existing employee ticket list is owner-scoped | Own tickets only | User IDs `[1,1,1,1]` | PASS |
| F08 | Existing user reads own migrated ticket | 200 | 200 | PASS |
| F09 | Existing user denied another user's ticket | 403 | 403 | PASS |

Full evidence: `evidence/existing-db-after-fix-output.json` and
`evidence/existing-db-after-fix-output.txt`.

## Migrated database compatibility matrix, historical pre-fix

Method: temporary copy of the migrated `tickets.db`, app under uvicorn, original
file untouched. This run captured the defect before the approved model fix.

| ID | Check | Expected | Actual | Result |
|---|---|---|---|---|
| D01 | `GET /health` | 200 | 200 | PASS |
| D02 | ORM read of an existing user | Role loaded successfully | `LookupError` | FAIL |
| D03 | `POST /token` for an existing user | 200 | 500 | FAIL |
| D04 | `GET /users` (Day 11 dependency) | 200 | 500 | FAIL |
| D05 | `GET /tickets` with a validly signed token for an existing user | 200 | 500 | FAIL |

Cause: the database stores lowercase `employee`, while the pre-fix
`SAEnum(UserRole)` expected the enum names `EMPLOYEE`/`AGENT`. Details:
`evidence/existing-db-role-defect-output.json` and
`evidence/manual-rbac-verification.md`. The defect is resolved by the post-fix
results above.

## Notes

- Employee denial returns `403` because the existing API confirms that the resource
  exists but is not accessible. This preserves existing status-code behavior.
- Missing tickets return `404` with `application/problem+json`.
- Unauthenticated access returns `401` before authorization logic runs.
- The isolated live checks prove the RBAC code paths work for users created by the
  current model.
- The post-fix migrated-copy checks prove the lowercase roles created by migration
  `0003` now load successfully and support existing-user login, `GET /users`, and
  authenticated ticket access.
- No browser UI check or screenshot was produced.
