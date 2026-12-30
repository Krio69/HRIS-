# HRIS: Employee Work Management, HRIS & Performance Evaluation System

Replaces a company Excel workbook (form NRS/HR/WS/003/2.0, "Work Sheet Year 2083") with a web app.

## Stack
- Backend: Python, Django, Django REST Framework, PostgreSQL (docker-compose for dev)
- Frontend: React (Vite) + Tailwind CSS + Recharts
- Auth: Django session cookies + CSRF (no JWT in localStorage)
- Tests: pytest + pytest-django (backend), Vitest (frontend)
- Layout: /backend (Django project "config", apps: accounts, organisation, calendar_app, planning, review, attendance, evaluation, notifications, audit, reporting), /frontend, docker-compose.yml, README.md

## Architecture rules
- Modular monolith. Business rules live in a service layer (services.py), never in views or the frontend.
- Evaluation engine = pure, fully unit-tested functions. Weights, grade bands, rounding and the weekly task limit come from versioned, effective-dated EvaluationConfig, never hard-coded.
- Never delete people or work: deactivate/archive. Reviews, attendance changes and scores are append-only or versioned.
- Every finalised monthly score stores an input snapshot (counts, leave, weights used).
- Audit log (append-only) for account, status, review, attendance and score changes.
- Object-level permissions: employee sees only own data; supervisor only assigned employees; admin all.
- Store AD dates; maintain a CalendarDay table with BS date, weekday, weekend flag, holiday name.

## Roles
Use Django Groups as database-backed roles and Django Permissions as capabilities; users may belong to multiple groups. Stable HRIS permission identifiers are mapped to Django permission codenames in `backend/accounts/permission_codes.py`, and backend checks use `User.has_perm()`. New groups may be added without source changes; adding a new permission capability requires a code-defined permission and migration.

Intern and Elucidator are employee classifications stored in `EmployeeProfile.employee_type`, not permission groups. Employee classification never grants access. The legacy `User.role` and `can_manage_attendance` fields remain during the compatibility period and must not be removed until a separately verified migration is approved.

Default groups are Super User, HR Administrator, Supervisor, Employee, and Department Head. Django `is_superuser` is a separate platform-level privilege: the Super User group never sets it. Only Django superusers may manage group permissions or assign privileged administrative groups; HR Administrators may assign only Employee, Supervisor, and Department Head. Protect the last active Django superuser. Scope employee data in backend querysets/services: employees see their own data, supervisors only currently assigned employees, and department heads only their authorized department. Frontend navigation is not authorization.

Record role and permission changes in the append-only audit log. Password recovery requires verified email, generic public responses, expiring single-use tokens, rate limiting, and session invalidation; administrative resets issue a temporary credential and require a password change. Use a shared cache (Redis in production) for rate limiting.

Admin creates accounts with unique immutable usernames and a one-time password (forced change at first login). Employees cannot change username or grant themselves groups or permissions.

## Workbook domain model
- One employee-year; 12 Nepali months Baisakh..Chaitra (year runs Baisakh-Chaitra); weeks Sun-Fri, Saturday weekend.
- Monthly plan: focus departments (Consulting, Organization, Accounts, Administration, Legal, Finance, Research and Development, Marketing and Sales, Human Resource, Digital Marketing, Others + free text), to-do list, initiatives.
- Weekly plan: max 10 tasks per week (configurable). Task fields: description, completion day (Sun-Fri), considerations, link, submission status, additional comments, added_by (employee/supervisor).
- Submission status: Yes, No, In Progress, On Hold, Postponed to next week/s.
- Review decision: Approved, Isn't Satisfactory, Re-Do (append-only ReviewRecord with reviewer, comment, timestamp). Re-Do creates a new TaskRevision; old revisions and reviews stay visible. Approved tasks are locked from employee deletion.
- Attendance (HR permission, per employee-month): full-day leave, half-day leave, sick leave, total working days, total working hours; present days is DERIVED. Leave lives only here.
- Monthly evaluation: Work Plan + Time Commitment (automatic), Innovative Contributions + Teamwork and Initiative (supervisor-entered, required, 0..weight cap, no default). Supervisor comments and review date per month. Provisional until checklist complete (attendance entered, all reviewable tasks reviewed), then Supervisor finalises and it locks; Admin can unlock with a reason (audited).
- Grades: A >= 90, B >= 80, C >= 70, else D, on the score rounded to 2 decimals.
- Quarterly = average of its 3 monthly finals (Q1 Baisakh-Ashad, Q2 Shrawan-Ashoj, Q3 Kartik-Poush, Q4 Magh-Chaitra). Annual = average of the 4 quarters. Months not evaluated are excluded from averages and the result is marked provisional.

## TEMPORARY DEFAULTS (company has not confirmed; keep configurable in EvaluationConfig and list each in README "Open decisions")
1. Weights: Work Plan 60, Time Commitment 20, Innovation 10, Teamwork 10.
2. Work Plan = approved_tasks / planned_tasks * weight, where planned_tasks = all tasks in the month's plan (including tasks with no status). Only the latest revision of a task counts; only Approved earns credit.
3. Half-day leave = 0.5 day (configurable factor). Sick leave counts as leave. Working hours are stored but not scored.
4. Employees may not see provisional scores until the supervisor finalises (configurable flag).
5. Monday approval and end-of-task review are one review mechanism; supervisor may add tasks to a plan.

## Known defects of the Excel workbook: do NOT replicate
Denominator counted only tasks that had a Submitted value; half-day counted as full leave; Innovation/Teamwork defaulted to full marks; annual grade referenced an empty cell; week-6 rows ignored; #DIV/0! on empty months; wildcard text matching of statuses.

## Golden test cases (must pass)
- 12 planned tasks, 9 Approved; working days 24, 1 full-day + 1 half-day leave; Innovation 7, Teamwork 8; factor 1.0 for half-day -> Work Plan 45.00, Time 18.33, total 78.33 -> C. With half-day 0.5 -> Time 18.75, total 78.75 -> C.
- Quarter of 78.33, 85.00, 91.50 -> 84.94 -> B.
- Empty month -> "not evaluated", never an error.

## Code standards
Type hints, docstrings on services, small functions, migrations committed, no secrets in git (.env.example), responsive and accessible UI (text + colour for statuses, large touch targets), plain-language labels for non-technical users. After each phase: run tests and update README.