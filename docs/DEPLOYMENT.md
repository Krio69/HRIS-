# Deploying NRS HRIS to Vercel and Neon

## How it fits together

```
Browser ── https://FRONTEND ── Vercel project 1 (frontend/): React files
                   │
                   └─ /api/* passed on by Vercel ─► Vercel project 2 (backend/): Django
                                                        ├─ Neon PostgreSQL
                                                        ├─ Redis (login and email rate limits)
                                                        └─ SMTP (verification and recovery email)
```

- The browser uses only the frontend address. `frontend/vercel.mjs` passes `/api` to Django, so session and CSRF cookies are first-party. There is no CORS access to configure, and other websites get none.
- Django Admin stays on the backend address, at `https://BACKEND/admin/`. Vercel collects its static files during the build.
- **Migrations never run during a build.** You run them yourself, as described below.
- Vercel's disk is temporary. HRIS has no file uploads, so nothing is lost today. See [File uploads](#file-uploads) before adding any.

## What you need

| Item | Where to get it |
| --- | --- |
| Neon database | <https://console.neon.tech> |
| Redis database (`rediss://` URL) | Upstash, through Vercel **Storage** or <https://upstash.com> |
| SMTP sender and password | Your email provider. Gmail needs a Google App Password |
| Django secret key and cron secret | Generate them with the commands below |
| Vercel account | Vercel's Hobby plan is for personal, non-commercial use. Check the terms; a company system normally needs Pro |

Generate two different secrets:

```powershell
.venv313\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(50))"
```

Store every value in a password manager. Never put one in Git.

## Step 1: Neon

1. In the Neon Console choose **New Project**. Pick PostgreSQL 17 and the **AWS Asia Pacific (Singapore)** region. The backend runs in Vercel's Singapore region (`sin1`, set in `backend/vercel.json`), so if you choose another region, change that too.
2. Open **Connect** and copy both connection strings:
   - **Connection pooling on**: the host contains `-pooler`. This is `DATABASE_URL` on Vercel.
   - **Connection pooling off**: the direct string, used on your computer for migrations and the import.

## Step 2: Create the tables

In PowerShell, from the project folder. Paste the **direct** string when asked:

```powershell
$env:DATABASE_URL = Read-Host "Direct Neon connection string"
.venv313\Scripts\python.exe backend\manage.py migrate --plan
.venv313\Scripts\python.exe backend\manage.py migrate
```

Keep this window for step 3. While `DATABASE_URL` is set, **every** Django command in this window uses Neon. When you finish, run `Remove-Item Env:DATABASE_URL` or close the window. New windows use local SQLite as before.

## Step 3: Move the SQLite data (optional)

Skip this for an empty system and create the first administrator instead: `.venv313\Scripts\python.exe backend\manage.py createsuperuser`.

1. Stop the local server so that nothing changes. In a **new** window, back up and export. SQLite is only read:

   ```powershell
   $stamp = Get-Date -Format yyyyMMdd_HHmmss
   Copy-Item backend\db.sqlite3 "backend\db_backup_before_neon_$stamp.sqlite3"
   .venv313\Scripts\python.exe backend\manage.py migrate --check
   .venv313\Scripts\python.exe backend\manage.py export_hris_data --output "hris_backup_$stamp.json"
   ```

   The file contains employee data and password hashes. Git ignores it. Delete it when the move is confirmed.

2. In the window from step 2, check the import. This loads everything, verifies it, and then undoes it:

   ```powershell
   .venv313\Scripts\python.exe backend\manage.py import_hris_data (Get-Item hris_backup_*.json | Select-Object -Last 1)
   ```

3. If it ends with `Check passed`, run the same command again with `--apply` at the end.

The import keeps every record ID, so links between records and the audit history stay correct. It checks foreign keys and compares the number of records in every table. It refuses to run if the target already has accounts, and any error undoes the whole import. Everyone signs in again afterwards with the same password.

**Verify it.** The printed table must show equal counts for `accounts.user`, `accounts.employeeprofile`, `organisation.department`, `organisation.designation`, and the rest. After step 6, also open a few people in **Employee Profiles** and compare department, designation, supervisor, and leave with the local system.

**Going back.** SQLite is unchanged, so the local system still works. To retry, create a new Neon branch or database and start at step 2.

## Step 4: Backend project on Vercel

**Add New > Project**, import `Krio69/HRIS-`, then:

| Setting | Value |
| --- | --- |
| Project name | For example `nrs-hris-api` |
| Root Directory | `backend` |
| Framework Preset | Django (detected from `manage.py`) |
| Build, Install and Output settings | Leave the defaults |
| Python version | 3.13, from `backend/.python-version` |
| Settings > Environment Variables | Enable access to **System Environment Variables** |

Environment variables. Add these for **Production** before the first deployment, because the build needs them too:

| Name | Value |
| --- | --- |
| `DJANGO_SECRET_KEY` | Your first generated secret |
| `DJANGO_DEBUG` | `0` |
| `DJANGO_ALLOWED_HOSTS` | Backend host without `https://`, such as `nrs-hris-api.vercel.app` |
| `FRONTEND_BASE_URL` | Frontend address, such as `https://nrs-hris.vercel.app`. Used in emails and trusted for CSRF |
| `DATABASE_URL` | Neon **pooled** string |
| `REDIS_URL` | `rediss://…` |
| `EMAIL_HOST`, `EMAIL_PORT` | Such as `smtp.gmail.com` and `587` |
| `EMAIL_USE_TLS`, `EMAIL_USE_SSL` | `TRUE` and `FALSE` for port 587 |
| `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | SMTP credentials |
| `DEFAULT_FROM_EMAIL` | Such as `NRS HRIS <hris@your-domain>` |
| `CRON_SECRET` | Your second generated secret |

Do not set `EMAIL_BACKEND`; production uses SMTP. Optional variables:

| Name | Default | Purpose |
| --- | --- | --- |
| `CSRF_TRUSTED_ORIGINS` | `FRONTEND_BASE_URL` | Comma-separated `https://` addresses, if there are several frontends |
| `DATABASE_CONN_MAX_AGE` | `0` | Seconds to keep a database connection open |
| `THROTTLE_PASSWORD_RESET`, `THROTTLE_EMAIL_VERIFICATION` | `5/hour` | Per-address limits; see [Limits](#limits-to-know-about) |
| `THROTTLE_PASSWORD_RESET_CONFIRM`, `THROTTLE_EMAIL_VERIFICATION_CONFIRM` | `10/hour` | As above |
| `PASSWORD_RESET_TIMEOUT` | `3600` | Seconds an email verification link stays valid |
| `LOGIN_MAX_ATTEMPTS`, `LOGIN_ATTEMPT_WINDOW_SECONDS` | `5`, `900` | Sign-in lockout |
| `TASK_REVIEW_REMINDER_DAYS`, `TASK_REVIEW_ESCALATION_DAYS`, `ATTENDANCE_REMINDER_BS_DAY` | `2`, `5`, `7` | Reminder timing |
| `DJANGO_HSTS_SECONDS` | `31536000` | Use `3600` for the first days on a custom domain |

Deploy, then open `https://BACKEND/api/auth/csrf/`. It should show a `csrfToken`.

## Step 5: Frontend project on Vercel

Import the same repository a second time:

| Setting | Value |
| --- | --- |
| Root Directory | `frontend` |
| Framework Preset | Vite |
| Build Command | `npm run build` (default) |
| Output Directory | `dist` (default) |
| Node.js version | 22.x or newer |
| Environment variable `BACKEND_URL` | `https://BACKEND`, with no path |

`BACKEND_URL` is optional: without it, `frontend/vercel.mjs` uses `https://hris-sandy.vercel.app`. The build stops if it is set to an invalid address. If the final frontend address differs from `FRONTEND_BASE_URL`, correct that variable in the backend project and redeploy the backend.

## Step 6: Check the live system

1. Open the frontend, sign in, and refresh the page. You should stay signed in.
2. Save something small, such as a draft in **My Details**. This confirms CSRF.
3. Open `https://FRONTEND/verify-email` directly. The app should load, not a 404.
4. Request a password recovery code and a verification email. The link must open the frontend.
5. Open `https://BACKEND/admin/` and confirm that it is styled.
6. Sign in as an employee and confirm that HR pages are not available.
7. In the backend project open **Cron Jobs** and choose **Run**. The log should show status 200.

## Later releases

1. Push to GitHub. Vercel deploys both projects from `main`.
2. If the release has new migrations, create a Neon branch as a restore point and run step 2 **before** pushing.
3. To undo a release, use **Instant Rollback** in Vercel. This does not undo database changes.

Preview deployments fail unless their variables are set. Never give previews the production `DATABASE_URL`; use a separate Neon branch.

## Scheduled reminders

`backend/vercel.json` calls `/api/notifications/cron/reminders/` daily at 01:00 UTC (06:45 in Nepal). On Hobby it can run at any time in the following hour. Vercel may occasionally skip or repeat a run and does not retry a failed one.

Repeats are harmless: a Redis lock stops overlapping runs, and each reminder has a unique key in the database. The monthly attendance reminder is sent on one BS day only, so if that day's run is missed, send it from the window in step 2 with `send_phase5_reminders --date YYYY-MM-DD`. Emails sent this way use your local email settings.

## File uploads

HRIS stores no uploaded files; the forms ask staff to give certificate copies to HR. If uploads are added, they must use **private** object storage, such as a private S3, Cloudflare R2, or Vercel Blob store, with short-lived signed links issued after a permission check. Vercel accepts request bodies up to 4.5 MB, so larger files must go from the browser directly to storage.

## Limits to know about

- **Requests** end after 300 seconds, and responses are limited to 4.5 MB. Large yearly Excel exports are the likeliest to come close.
- **Email** is sent during the request, so a slow mail server makes that page slow.
- **Rate limits by address.** Vercel replaces the visitor's address when a request passes through a proxy. After deploying, request a recovery code from two different networks. If they appear to share one limit, raise the four `THROTTLE_…` values. Sign-in lockout and the limit of five emails per account per hour do not depend on this.
- **Backups.** Neon keeps a limited history that depends on the plan. Also export regularly with `pg_dump` and the direct string.

## If Vercel does not suit

The same backend runs on any host that supports containers, such as Railway, Render, or a VPS, using `backend/Dockerfile` with `gunicorn config.wsgi:application`. Set `DJANGO_TRUST_PROXY_HEADERS=1` only if that host always overwrites `X-Forwarded-Proto` and `X-Real-IP`. Then change `BACKEND_URL`; the frontend needs no other change.
