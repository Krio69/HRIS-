# HRIS Work Management

Employee work-management and HRIS system. Phases 2 through 4 add planning, review, attendance, monthly evaluation, and reporting.

## Stack and structure

- `backend/`: Django, Django REST Framework, PostgreSQL, session-cookie authentication
- `frontend/`: React, Vite, Tailwind CSS, and Recharts
- `docker-compose.yml`: PostgreSQL, backend API, and frontend development server
- `backend/accounts`, `backend/organisation`, `backend/calendar_app`, `backend/audit`: accounts, access control, supervisor assignments, calendar, and audit history
- `backend/planning`, `backend/review`, `backend/notifications`: employee planning, supervisor review, and in-app notifications
- `backend/attendance`, `backend/evaluation`: attendance and performance scoring
- `backend/presence`: online check-in/check-out sessions, separate from official attendance
- `backend/messaging`: private staff chat, the company-wide Everyone room, and the online list
- `backend/leave`: configurable leave types, requests, decisions, and scoped review
- `backend/reporting`: role-scoped dashboards, timeliness reports, and Excel exports

## Run locally

1. Copy `.env.example` to `.env` and set unique local values for the Django secret key and database password. Development email uses a redacted console backend; production SMTP credentials belong only in the private production environment. Never put real credentials in `.env.example`.
2. Start the development services in the background with `docker compose up --build -d`.
3. Open the frontend at <http://localhost:5173>. Django admin is at <http://localhost:8000/admin/>.
4. Create an initial administrator using:

   ```sh
   docker compose exec backend python manage.py createsuperuser
   ```

   The command creates the account with the **Super User/Admin** HRIS role. Its first sign-in requires a password change.
5. Seed the 2083 calendar using:

   ```sh
   docker compose exec backend python manage.py seed_calendar_2083
   ```

   The command is repeatable. It corrects dates in place and keeps existing holidays, plans, and attendance links.

No default account or production credential is included. `createsuperuser` creates the initial account with the Super User/Admin HRIS role.

### Run without Docker (SQLite)

If Docker Desktop is not installed, Python and Node.js can run the app directly. The backend defaults to SQLite when `DATABASE_URL` is unset. In one PowerShell window:

```powershell
Set-Location backend
.\.venv\Scripts\Activate.ps1
# If Django is missing from this backend environment, install its dependencies:
python -m pip install -r requirements-dev.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py seed_calendar_2083
python manage.py runserver 127.0.0.1:8000
```

In a second PowerShell window:

```powershell
Set-Location frontend
npm run dev
```

The frontend proxy defaults to `http://127.0.0.1:8000` for this mode. Django loads `.env` from the repository root based on the settings file location, regardless of the current working directory. Existing process environment variables take precedence. Docker Compose interpolates the same root `.env` and explicitly passes the backend settings into the container.

### Deploy to Vercel and Neon

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for the full procedure, including moving the SQLite data.

### Email and production configuration

- The `.env.example` file contains placeholders only. Development always selects the redacted console backend; it prints only a generic delivery notice and never prints addresses, subjects, links, or message bodies. Production requires `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend` and environment-provided `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, and `DEFAULT_FROM_EMAIL`. For Gmail submission use `smtp.gmail.com`, port `587`, TLS enabled, and SSL disabled. Use an organization-approved Google App Password; never commit it.
- Boolean environment settings accept `1`/`0`, `true`/`false`, `yes`/`no`, and `on`/`off`, case-insensitively. TLS and SSL cannot both be enabled.
- Production uses the configured SMTP backend. Standard Django console output is not used because it can print verification links and recovery codes. SMTP errors are reported by error category only; credentials and raw exception messages are not returned to the frontend or written to application logs.
- With `DJANGO_DEBUG=0`, Django requires an explicit secret key, allowed hosts, trusted CSRF origins, database URL, shared Redis URL, an `https://` `FRONTEND_BASE_URL`, and complete SMTP sender/credentials. The development Compose defaults do not substitute weak Django or database passwords.
- `PASSWORD_RESET_TIMEOUT` configures Django’s email-verification token lifetime. Password recovery OTPs retain the existing five-minute expiry, attempt limit, single-use behavior, and rate limits.

## Phase 1 features

- Custom user accounts with immutable usernames, employee profiles, and department/designation master lists.
- Session login/logout, CSRF protection, session status endpoint, and forced first-login password change.
- Database-backed roles using Django Groups and Permissions. Default groups are Super User, HR Administrator, Supervisor, Employee, and Department Head; users can hold multiple groups, and additional groups can be created without changing source code.
- Employee type (Intern, Elucidator, or Employee) is stored separately from access groups. Employee type alone does not grant permissions.
- Server-enforced permission checks, supervisor/department-scoped employee query helpers, operational-group assignment restrictions, and audit events for role and permission changes.
- Admin account creation requires a unique organization email, which is normalized and used as the new account's immutable username. A one-time password is returned only in the create response; accounts can be deactivated/reactivated or deleted from **User accounts**. Deleting an account with no history removes it permanently. Deleting one with history sets `deleted_at` (migration `accounts.0013_user_deleted_at`): the person can no longer sign in and leaves the user list and dashboards, while all records are kept. Its email can be used for a new account, which starts with no history. All of this is audited. Active employee profiles are assigned the Employee group during migration, and new profiles receive it automatically.
- Email verification with expiring, single-use links, and verified-email password recovery with hashed six-digit OTPs, five-minute expiry, attempt limits, resend cooldowns, generic responses, shared-cache rate limits, session invalidation, and audited administrator-issued temporary-password resets.
- Effective-dated supervisor assignments with a database uniqueness constraint allowing only one open assignment per employee.
- BS 2083 calendar month/day/week records, AD dates, Sunday-Friday week records, Saturday weekend flags, and an editable holiday list in Django admin.
- Append-only audit-event model and service, with account and supervisor-assignment events.
- Admin user and supervisor-assignment pages; role-specific shell and sign-in/password-change screens.

## Access control and password recovery

- The legacy `User.role` and `can_manage_attendance` fields remain during the transition. A data migration maps legacy roles into Django groups and translates the attendance flag to the `attendance.manage` permission without removing those fields.
- Django `is_superuser` remains the platform-level privilege. The **Super User** group does not set that flag. Only Django superusers can grant sensitive administrative groups or edit group permissions; HR Administrators can assign only Employee, Supervisor, and Department Head groups.
- Default group grants are in `backend/accounts/permission_codes.py`. The permission catalogue uses stable application identifiers such as `users.view` and `attendance.manage`, backed by Django permissions.
- Existing account emails are not considered verified by migration. A signed-in user can request a verification link, and authorized administrators can resend it. Verification links and recovery codes are sent only by email and are never returned in API responses, printed to the frontend, or written to application logs. Do not use Django's console email backend because it prints those messages to the terminal.
- Configure the organization's authorized email service through `.env` to send verification and password-recovery messages. Set `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, and `DEFAULT_FROM_EMAIL` using values provided by the organization. No specific email provider is assumed. The same variables are passed to the Docker backend service. Do not commit the real `.env` file or SMTP credentials.
- OTPs are six digits, expire after five minutes, are single-use, and allow at most five verification attempts. Requests have a 60-second resend cooldown and per-email/IP rate limits. An account must have a verified organization email to use self-service recovery; users without one need an administrator-issued temporary password.
- Docker Compose uses Redis as the shared cache for rate limiting; production deployments should set `REDIS_URL` to a shared Redis service. Without it, local development uses per-process memory cache.
- Configure `FRONTEND_BASE_URL` to the public frontend origin. `PASSWORD_RESET_TIMEOUT` sets the email-verification link lifetime in seconds (default: 3600).
- Password recovery is linked from the sign-in page. Users without a verified email require an administrator-issued temporary password, shown only once and requiring a password change at next sign-in.

## Phase 2: Work planning and reviews

- Employees create one monthly plan per Nepali calendar month with a goal, department focus areas, to-do items, and initiatives. To-do completion is tracked without deleting plan history.
- Weekly plans use the existing BS calendar weeks. Employee tasks include description, completion day (Sunday-Friday), considerations, link, submission status, additional comments, and whether the employee or supervisor added the task.
- The versioned `EvaluationConfig` sets the task limit effective from an AD date. The initial setting is 10 tasks per employee/calendar week. Only Django platform superusers can add a new effective-dated setting in Django admin; existing settings cannot be edited or deleted.
- Employees can autosave task drafts, add progress entries, submit work, and carry a postponed task into an existing later weekly plan. Carried-forward tasks link to their source. A single employee cannot exceed the effective weekly task limit across monthly plans.
- Submitted task fields are locked while awaiting review. Assigned supervisors can approve, mark a task unsatisfactory, or request a re-do. Re-Do stores the reviewed version and feedback as history before opening a new revision. Reviews and progress entries are append-only; approved tasks cannot be archived.
- Supervisors see only employees currently assigned to them. Employee and department scopes are enforced in backend querysets and services. Team overview, review queue, task history, and notification endpoints use session-cookie authentication and CSRF protection.
- In-app notifications are created for review requests and completed reviews. Employees use **My Month** and **My Week**; supervisors use **Team work** for their team overview and review queue.
- Database migrations: `planning.0001_initial`, `review.0001_initial`, `notifications.0001_initial`, and `notifications.0002_initial`. Apply them with `python manage.py migrate` (or `docker compose exec backend python manage.py migrate`) after backing up any database with existing data.

Phase 2 does not implement reporting.

## Phase 3: Attendance and monthly evaluation

- HR Administrators with `attendance.manage` can maintain legacy monthly attendance entries and use **Daily Attendance** for date-based records. Monthly corrections create new append-only versions; daily-derived monthly versions preserve present, absent, half-day, leave, and working-hour totals.
- `EvaluationConfig` is the single effective-dated source for temporary score weights, grade bands, rounding precision, half-day leave factor, provisional visibility, and the weekly task limit. The migration copies existing `PlanningConfiguration` rows before removing that duplicate source.
- The pure `evaluation/engine.py` module has no Django or database dependency. It calculates Work Plan, Time Commitment, Innovation, Teamwork, rounded total, and grade, and returns intermediate values for explanation.
- Monthly evaluations remain provisional until attendance is entered, reviewable tasks are reviewed, required supervisor scores are entered, and a review date is set. Finalisation stores the task, attendance, configuration, score, and calculation snapshot and locks that version.
- Reopening a final score requires an HR Administrator with `evaluations.unlock` and a reason. The final version remains unchanged; unlocking creates an editable successor and writes an audit event.
- Employees see final monthly results by default. Configuration can permit provisional visibility. Quarterly and annual averages include evaluated final months only and are marked provisional while any period is incomplete.
- Supervisors use **Monthly evaluations** for their currently assigned team. HR uses **Attendance** and can unlock final evaluations. Employees use **My Performance** for monthly, quarterly, and annual results.
- Monthly scorecards use the browser's print dialog; choose **Save as PDF** to download a PDF without exposing scores to a third-party conversion service.
- Phase 3 migrations: `attendance.0001_initial`, `evaluation.0001_initial`, `evaluation.0002_copy_planning_config_and_grant_admin`, and `planning.0002_delete_planningconfiguration`.

## Daily attendance management

- HR Administrators use **Daily Attendance** to filter active employee profiles, record status and check-in/out, stage bulk changes, and save one date at a time. Existing records are labeled as saved; edits require a reason and are retained in append-only attendance history and the audit log.
- Employee, supervisor, and Department Head daily/monthly reads use the existing own, currently-assigned-team, and authorized-department scopes. Only users with `attendance.manage` can write attendance.
- Saturdays and configured holidays are excluded from monthly working days. Attendance before an employee's `started_on` date or for an inactive account cannot be recorded. An approved leave is suggested on unrecorded dates; conflicting saved attendance is reconciled with an audit history entry when leave is approved. Employees can cancel approved leave, which restores attendance values changed by that approval and recalculates the affected month.
- Daily changes and approved-leave decisions append a new `AttendanceRecord` revision, reusing the existing monthly record/evaluation relationship. Provisional evaluations read the latest attendance revision; finalized evaluations keep their original input snapshot until the existing unlock-and-revision workflow is used.
- Migration `attendance.0002_attendancehistory_dailyattendance_and_more` adds the unique employee/date daily record and its audit history, plus daily-source summary fields on versioned monthly attendance. It does not remove or rewrite existing attendance records. Review and back up the database before applying it; migrations are not applied by this feature implementation.
- To test manually: apply migrations in a development database, seed the BS calendar and configure evaluation settings, sign in as an HR Administrator, open **Daily Attendance**, select a working date, mark employees, optionally set check-in/out and remarks, and save. Verify the monthly attendance page shows the updated counts and that corrections appear in history. Submit and approve a leave request to verify its daily status and monthly summary; cancel an approved leave to verify the prior attendance is restored. Sign in as an employee, supervisor, and Department Head to verify the respective own/team/department read scopes and that writes are denied.

## Phase 4: Reporting and roll-ups

- Finalising or unlocking a monthly evaluation refreshes the employee's quarterly and annual roll-up records. Roll-ups use the most recent final monthly version, average only months with final scores, and remain provisional when any expected month is missing. The annual grade is calculated from its rounded annual average using the effective grade bands.
- The employee dashboard shows current-week task progress, reviews waiting for a supervisor, and the final-score trend. Supervisor dashboards show assigned-team cards, review-queue ages, a month-end checklist, and an all-pending supervisor-timeliness table. The administrator dashboard summarizes evaluation completion, task approvals, grades, review backlog, and attendance completeness.
- Employees, supervisors, Department Heads, and HR Administrators can export their authorized month or full year as `.xlsx` workbooks. An employee full-year PDF pack is available from **My Performance** using the browser's **Print / Save as PDF** option.
- HR Administrators can add immutable effective-dated evaluation settings versions. The audit-log page supports filters by action, object type, actor ID, and date range; HR Administrators have all-event access, while users with only `audit_logs.view` can see their own events.
- Phase 4 migrations: `accounts.0007_alter_user_options` and `evaluation.0003_annualevaluation_quarterlyevaluation`. Apply migrations after taking a database backup.

## Phase 5: Notifications and login security (Stage 1)

- Existing task notifications are extended for leave, daily-work, attendance, and review reminder events. Notification emails are sent only to active users with verified email addresses and enabled per-category preferences. Preference changes are audited.
- Login failures are counted in the configured cache by a one-way hash of the normalized username and client address. The temporary default is 5 attempts in 900 seconds; successful login clears that counter. Production already requires `REDIS_URL`, so production throttling uses shared persistent Redis cache.
- Run `python manage.py send_phase5_reminders` once daily at 09:00 Asia/Kathmandu. The command is idempotent and uses the Nepali calendar day 7 to send HR attendance reminders for the prior BS month. Task review reminders begin after 2 days and escalate to HR after 5 days. To verify a date without waiting, use `python manage.py send_phase5_reminders --date YYYY-MM-DD`.

## Phase 5: Leave requests (Stage 2)

- Employees submit and cancel their own pending or approved leave requests. Pending and approved ranges cannot overlap; rejected and cancelled requests do not block a new request.
- Supervisors can view and decide requests only for employees currently assigned to them. HR Administrators with leave-review permissions can review all requests. Unassigned supervisors receive no employee leave records.
- Rejection requires a reason. The reason is stored on the request and in append-only decision history, and is visible in the employee's request detail.
- Requests cannot be deleted. Approvals, rejections, cancellations, and leave-type changes are audited; decisions are append-only.
- Approved applications remain separate records, but are incorporated into daily attendance suggestions and the centralized monthly attendance calculation. Approval/cancellation refreshes the affected monthly attendance version and does not change a finalized evaluation snapshot.
- Four initial leave types (Annual, Sick, Casual, Unpaid) are seeded by migration. Platform superusers can add types and update labels or deactivate types in Django admin; types cannot be deleted and codes are immutable.
- New additive migrations are `accounts.0008_alter_user_options`, `leave.0001_initial`, and `notifications.0004_alter_notification_event`. Stage 1 also adds `notifications.0003_notification_dedupe_key_notification_email_category_and_more`. The reversible `accounts.0010_remove_department_head_global_scope_permissions` migration removes only organization-wide attendance and reporting grants from the Department Head group. Apply migrations only after backing up any database with existing data.

## Staff chat

- Signed-in staff can message each other from the chat bubble at the bottom right of every page. Only the two people in a direct conversation can read it in HRIS.
- **Everyone** is one company-wide room, pinned above the direct messages. Every active employee is a member, and new accounts join automatically. All members can read everything in it.
- In the room, people can reply to a message or mention someone with `@` and their name. Only a reply or a mention shows a pop-up; other room messages just add to the unread badge.
- **Seen by** appears under the newest room message and under your own newest one, with the names of the people who have read it. Every member can see these names.
- Room messages arrive with the same 4-second request as direct messages. The room's own endpoints are `POST /api/messages/everyone/` (send), `POST /api/messages/everyone/read/`, and `GET /api/messages/everyone/members/`.
- The page asks for news every 4 seconds with `POST /api/messages/poll/`, because the Vercel deployment cannot hold WebSocket connections. It stops while the tab is hidden, and new messages appear when the person returns.
- Chat shows someone as online while they are checked in with **I'm Online**, or while they have HRIS open on screen (seen in the last 30 seconds).
- Each person can send 30 messages a minute, direct and room messages together (`THROTTLE_STAFF_MESSAGE`). Opening a conversation shows the last 100 messages and anything unread.
- Migrations: `messaging.0001_initial`, `messaging.0002_everyone_room`, and `messaging.0003_seed_everyone_room` (creates the room and adds current employees). Apply them before running this version: signing out and creating accounts also use these tables.

## Online presence

- Users with `presence.record_own` can use **I'm Online** and **I'm Checking Out**. Times come from the server and are shown in Nepal time. A database constraint allows one active session per user, and sessions cannot be deleted.
- Presence never creates or changes attendance records.
- Users with `presence.view_all` (HR Administrator and Super User groups, and platform superusers) can open **Online Users**. Supervisors and Department Heads cannot.
- Each check-in and check-out is audited and creates one in-app notification per authorized HR user. No email is sent for these events.
- A session stays open until the employee checks out; there is no automatic check-out.
- Migrations: `presence.0001_initial`, `accounts.0011_presence_and_calendar_permissions`, and `notifications.0005_presence_events`.

## My Details

- The first visit opens the employee information form, based on both workbooks in `docs/reference-forms/`. **Save Draft** accepts an incomplete form; **Submit for Review** needs every required field. Once anything is saved, the page shows **Personal Details** and **Employee Overview** instead.
- Statuses: Not Started, Draft, Submitted for Review, Approved, and Changes Requested. Any change to a submitted or approved profile returns it to Draft, so an approval always covers exactly what HR reviewed.
- Date of birth can be entered in Nepali (BS) or English (AD); the other is filled in and both are stored (`date_of_birth_bs`, `date_of_birth`). The form and the server use one table of month lengths, `backend/accounts/data/bs_month_lengths.json` (BS 2000 to 2089).
- Addresses use Province, District and Municipality lists from `backend/accounts/data/nepal_places.json` (7, 77 and 753 entries). Another country switches to free text. Sources and licenses are in `backend/accounts/data/NOTICE.md`.
- Before submitting, Nepali nationals need a National Identity Card number and other nationals need a passport number, country and expiry date. Everyone needs two emergency contacts and one education entry. Drafts can be incomplete.
- Answers saved before these lists existed are kept as typed when they cannot be matched, and the form asks the employee to choose again.
- All fields, required flags, and validation are defined once in `backend/accounts/profile_fields.py`. The workbook's office email password is deliberately not stored.
- **Employee Profiles** lets HR search profiles, review submissions, update employment information, and see the change history. It uses `profiles.view`, `profiles.view_sensitive` (PAN, bank, and identification details), `profiles.review`, and `profiles.manage_employment`, granted to the HR Administrator and Super User groups. Supervisors and Department Heads have none of these. HR users cannot review their own profile or change their own employment information; platform superusers can.
- The organization email is the sign-in name and is read-only on this page.
- Only the owner and authorized HR users can read these details through the API. The audit log records which personal fields changed, not their values; employment changes include the old and new values.
- Migrations: `accounts.0012_personaldetails`, `accounts.0014_employee_profile_workflow`, `accounts.0015_profile_permissions_and_drafts`, `accounts.0016_nepal_profile_fields`, and `notifications.0006_profile_events`.

## Company calendar

- Every signed-in user can open **Company Calendar**. Users with `calendar.manage` can add, edit, and remove holidays; changes are audited.
- `python manage.py import_company_calendar` checks the 2083 workbook and previews date corrections and holidays without saving. Add `--apply` to save. It can be repeated and never changes an existing holiday. New holidays get their festival names from the list in that command.
- Each day shows its tithi from the published BS 2083 table in `calendar_app/tithi.py`. Add a table there for each new year.
- The workbook marks holidays with yellow cells but does not name them. They are imported as "Company holiday" for HR to rename.
- Holidays are non-working days in the existing attendance rules, so they affect a month's working days the next time that month is recalculated.

## Design system

Colours are defined once, as tokens in `:root` at the top of `frontend/src/styles.css`; `frontend/tailwind.config.js` exposes them as utilities such as `bg-brand` and `text-danger`. Change a token there to change it everywhere.

- Navy is navigation and page headers, teal is primary actions, lavender is secondary actions and leave, green is success, amber is pending, and red is errors and absence.
- Use the shared `PageHeader`, `StatCard`, `StatusBadge`, `Skeleton` and `Icon` components. Use `confirmAction` in place of `window.confirm`.
- Tailwind removes class names it cannot find in the source. Styles for names built at runtime, such as `badge-${tone}`, must stay outside `@layer`.

## Tests

Run backend tests locally:

```sh
cd backend
python -m pytest
```

The backend tests include quarter/year recomputation, correct annual grading, workbook contents and download permissions.

Run frontend tests and production build:

```sh
cd frontend
npm test -- --pool=vmThreads --maxWorkers=1
npm run build
```

Before applying schema changes to a database with real data, take a database backup and test migrations against a restored copy.

## Assumptions and boundaries

- BS 2083 Baisakh 1 is seeded as AD 2026-04-14. Month lengths are held in `calendar_app/services.py` and match the NRS Work Sheet (Year 2083) workbook, including Ashoj with 31 days and Chaitra with 30.
- Supervisor assignment `valid_to` is exclusive; a new assignment starts on the date the preceding assignment ends.
- Departments and designations can be added from **User accounts** while creating a user (`organisation.manage_departments` / `organisation.manage_designations`). Django admin is used for renaming or deactivating them. Application features are exposed through permission-gated pages and APIs.

## Open decisions

The company has not confirmed these evaluation defaults. They are versioned in `EvaluationConfig`, not hard-coded in the engine:

- Work Plan 60, Time Commitment 20, Innovation 10, and Teamwork 10.
- Work Plan credit is approved latest task revisions divided by all planned tasks in the month; tasks without a submission status stay in the denominator.
- A half-day leave instance counts as 0.5 day. Sick leave counts as leave; working hours are stored but do not affect the score.
- Employees cannot view provisional scores until finalisation.
- Grade bands are A at 90, B at 80, C at 70, otherwise D; scores are rounded to two decimal places using half-up rounding before grading.
- The weekly task limit is 10 across all monthly plans for the same employee and BS calendar week.

The following Phase 5 behaviors are temporary defaults pending company confirmation:

- Leave types begin as Annual, Sick, Casual, and Unpaid; the list is intended to be configurable.
- Pending and approved leave requests block overlapping requests; rejected and cancelled requests do not.
- A missing daily entry remains unrecorded; it does not earn present-day credit in a daily-derived monthly summary. Half-day attendance uses the effective `EvaluationConfig.half_day_leave_factor` when calculating present-day equivalents.
- Daily work reports have their own submission and review history and link to a weekly task when applicable.
- Leave file uploads are not enabled initially; employees can provide notes and links.
- Login throttling allows 5 failures per normalized username/client-address pair in 15 minutes, using shared cache and generic error responses.
- Users can opt out of non-security email categories individually. Verification and password-recovery messages are not controlled by these preferences.
- Reminder runs are scheduled daily at 09:00 Asia/Kathmandu. Attendance reminders run on BS day 7 for the preceding BS month; task review reminders begin after 2 days and escalate to HR after 5 days. HR recipients are users with `attendance.manage`; task reminders go to currently assigned supervisors.
- Development uses a custom redacted console email backend rather than Django's body-printing console backend. Production email uses environment-configured SMTP.

## Phase 5: Operations and infrastructure (Stage 5)

- `docker-compose.prod.yml` is a documented production-oriented compose example using Gunicorn, PostgreSQL, Redis, WhiteNoise, a built React dist volume, and Nginx. It does not deploy or issue TLS certificates. Terminate HTTPS at the organization-approved proxy/load balancer, enable the forwarded-protocol headers, and keep `DJANGO_SECURE_SSL_REDIRECT=TRUE`.
- Production middleware enables HSTS defaults, secure cookies, content-type sniffing protection, a same-origin referrer policy, and same-origin cross-origin opener policy. Override HSTS environment settings only after confirming HTTPS is stable.
- Use `python manage.py backup_database --output <secure-path>` for a Django JSON backup. It is intended for bounded/app-level backup testing and never prints backup contents. Organization PostgreSQL backups may require vendor-native `pg_dump`; validate restore into a separate database before any real recovery.
- The backup/restore pytest verifies JSON data against a separate temporary SQLite database alias and does not change the project database.
- `python manage.py seed_phase5_demo --allow-demo-data` is restricted to `DJANGO_DEBUG=1`. It seeds only temporary leave types and does not create users, passwords, assignments, attendance, evaluations, or business records.
- Production demo data and database reset/flush operations are prohibited. No migration or command in this implementation deletes or resets live records.
- The temporary leave, daily-work, reminder, login-throttling, and email preference defaults remain listed above until the company confirms them.
