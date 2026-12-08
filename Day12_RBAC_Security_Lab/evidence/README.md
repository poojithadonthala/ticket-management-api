# Day 12 Evidence Inventory

## Read first

| File | Contents |
|---|---|
| `final-verification-summary.md` | Concise final status and verification results |
| `manual-rbac-verification.md` | Manual/live verification method, results, and resolved defect |
| `implementation-summary.md` | Implementation scope, changed files, limitations, and current state |
| `threat-assessment.md` | Threat register, including resolved T-11 |
| `authorization-test-matrix.md` | Automated, live, and migrated-database matrices |

## Verification output

| File | Contents |
|---|---|
| `db-baseline.txt` | Read-only database revision, counts, timestamp, and SHA256 baseline |
| `pytest-final.txt` | Pre-fix automated pytest run: 31 passed, 1 warning |
| `pytest-after-fix.txt` | Post-fix automated pytest run: 33 passed, 1 warning |
| `pytest-migration-compat-after-fix.txt` | Migration-schema regression tests: 2 passed |
| `manual-rbac-verification-output.json` | Full 44-check live API result set |
| `manual-rbac-verification-output.txt` | Human-readable 44-check live API table |
| `existing-db-after-fix-output.json` | Migrated-database post-fix results: 9 passed |
| `existing-db-after-fix-output.txt` | Human-readable migrated-database post-fix results |
| `existing-db-role-defect-output.json` | Historical pre-fix migrated-database defect evidence |
| `existing-db-role-defect-output.txt` | Human-readable historical pre-fix defect evidence |
| `live_verification.py` | Reproducible isolated live API verification script |
| `existing_db_after_fix_verification.py` | Reproducible post-fix migrated-copy verification script |
| `existing_db_defect_check.py` | Reproducible historical pre-fix migrated-copy check |
| `screenshot-instructions.md` | Manual screenshot checklist; no screenshots claimed |

## Scan reports

| File | Contents |
|---|---|
| `scans/bandit-before.txt` | Bandit before changes |
| `scans/bandit-after.txt` | Bandit after changes, full project |
| `scans/bandit-after-app-only.txt` | Bandit after changes, app/migrations/seed only |
| `scans/pip-audit-before-lock.json` | pip-audit before, lock file |
| `scans/pip-audit-before-installed.json` | pip-audit before, installed environment |
| `scans/pip-audit-after-lock.json` | pip-audit after, lock file |
| `scans/pip-audit-after-installed.json` | pip-audit after, installed environment |
| `scans/npm-audit-before.json` | Day 11 npm audit before |
| `scans/npm-audit-after.json` | Day 11 npm audit after |

## Current status

- Automated tests after the fix: **33 passed**; migration-compatibility regression
  tests: **2 passed**.
- Live API RBAC checks on isolated temporary database: **44 / 44 passed**.
- Migrated `tickets.db` copy after the fix: **9 / 9 passed**. Existing-user login,
  `GET /users`, authenticated ticket access, owner scoping, and cross-user `403`
  denial all work.
- Historical pre-fix migrated-copy failure is retained as defect evidence; the role
  mapping is now aligned with the lowercase database values.
- No browser UI check or screenshot was performed.
- No migration was run. No dependency, Day 11 file, or database file was changed.
