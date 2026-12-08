# Screenshot Instructions

> **Current status: not yet executed.** The role mapping defect is resolved, so the
> app can now load existing lowercase `employee` roles. The post-fix API checks pass
> against a temporary copy of the migrated database. No browser screenshots were
> produced for this verification round.

These instructions are for the **post-fix** checkpoint. Do not run them until the
API verification is accepted and a local app instance is available for the UI
checklist.

## Safety rules

- Never screenshot or paste a real `SECRET_KEY`, access token, password hash, or
  production database value.
- Use synthetic lab accounts only.
- Redact the `Authorization: Bearer ...` value in screenshots if it is visible.
- Do not modify the Day 11 frontend project.

## 1. Migration status

Run:

```powershell
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic heads
```

Capture a screenshot showing:

- current revision: `0003_user_role`
- head revision: `0003_user_role`

## 2. Existing user preservation

After migration, verify all existing users are employees:

```powershell
.\.venv\Scripts\python.exe -c "from app.database import SessionLocal; from app.models import User, UserRole; from sqlalchemy import select; db=SessionLocal(); print([(u.email, u.role) for u in db.scalars(select(User)).all()]); db.close()"
```

Capture a screenshot showing existing synthetic users with `UserRole.EMPLOYEE`.

Also verify ticket/comment counts before and after migration if available.

## 3. Start the API

Use a local lab secret without showing it on screen:

```powershell
$env:SECRET_KEY = "<local-lab-only-secret>"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Do not screenshot the terminal command if it contains the secret.

## 4. Employee cross-user denial

Using Swagger UI or an HTTP client:

1. Register `employee-a@example.test`.
2. Register `employee-b@example.test`.
3. Log in as employee A, create a ticket.
4. Log in as employee B.
5. Attempt `GET /tickets/{ticket_id}` for employee A's ticket.

Capture the `403` response with the detail:

```json
{"detail":"You do not have permission to access this ticket."}
```

## 5. Agent access

Promote a synthetic test account using trusted local database state:

```powershell
.\.venv\Scripts\python.exe -c "from app.database import SessionLocal; from app.models import User, UserRole; from sqlalchemy import select; db=SessionLocal(); u=db.scalar(select(User).where(User.email=='agent@example.test')); u.role=UserRole.AGENT; db.commit(); db.close(); print('agent promoted')"
```

Log in as the agent and capture:

- `GET /tickets` returning tickets owned by employees.
- `GET /tickets/{id}` on an employee ticket returning `200`.
- `POST /tickets/{id}/comments` returning `201`.
- `PATCH` returning `200`.
- `DELETE` returning `204`.

## 6. Self-promotion attempt

Register a new user with an extra role field:

```json
{
  "name": "Self Promotion Attempt",
  "email": "promotion@example.test",
  "password": "LongerPass123!",
  "role": "agent"
}
```

Capture:

- registration returns `201`
- the new user is still an employee in the database
- the user receives `403` when reading another employee's ticket

## 7. `user_id` manipulation attempt

As an employee, create a ticket with another user's `user_id` in the body. Capture
that the response `user_id` is the authenticated employee's ID, not the supplied ID.

Repeat for a comment and capture that the comment author is the authenticated user.

## 8. Login rate limiting

Using a dedicated synthetic account, submit six incorrect `/token` requests for the
same email in a short period.

Capture:

- first five responses: `401`
- sixth response: `429`
- `Retry-After` header visible

Do not perform this test against accounts or systems you do not own.

## 9. Password policy

Capture:

- an 8-character password registration returning `422`
- a 12-character common password returning `422`
- a strong password of at least 12 characters returning `201`

## 10. Test and scan evidence

Capture terminal output for:

```powershell
.\.venv\Scripts\python.exe -m pytest
python -m bandit -r app migrations seed.py tests -f txt
uvx --from pip-audit pip-audit -r requirements-lock-day12.txt
npm audit --json
```

The recommended saved evidence is already under:

- `Day12_RBAC_Security_Lab/before/`
- `Day12_RBAC_Security_Lab/after/`
- `Day12_RBAC_Security_Lab/authorization-test-matrix.md`
- `Day12_RBAC_Security_Lab/threat-assessment.md`

## 11. Final evidence checklist

- [ ] `tickets.db` backup exists
- [ ] `alembic current` shows `0003_user_role`
- [ ] Existing users are employees
- [ ] Existing tickets/comments preserved
- [ ] Employee own access works
- [ ] Employee cross-user access returns `403`
- [ ] Agent access works across employee tickets
- [ ] Self-promotion attempt remains employee
- [ ] `user_id` manipulation does not change ownership/author
- [ ] Rate limit returns `429`
- [ ] Password policy rejects weak/common passwords
- [ ] Full pytest suite passes
- [ ] Before/after Bandit reports saved
- [ ] Before/after `pip-audit` reports saved
- [ ] `npm audit` report saved
- [ ] No secrets or tokens visible in screenshots
