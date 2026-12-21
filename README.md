# Hospital ERP — Medora V0.1

A development prototype for customizable, multi-branch hospital deployments. No real patient or employee data should be entered. Not production-ready.

## Run the dashboard in VS Code (Windows)

1. Open VS Code, then **Terminal → New Terminal**.
2. Clone and open the repository:

```powershell
git clone https://github.com/kollativamsi/Hospital-ERP.git
cd Hospital-ERP
code .
```

If already cloned, open its folder and use `git pull` (commit/stash your own changes first).

3. Open a terminal in VS Code. Install Node.js (LTS) if needed, then:

```powershell
cd frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5173 in your browser. The dashboard supports synthetic demo mode immediately, even without Django. Do not enter any sensitive data. Use the Source Control icon to review changes and `docs/DEVELOPMENT.md` to track tasks. You can also use **Terminal → Run Task → ERP: Start frontend** after installing packages.

## Run the Django API (second terminal, Windows PowerShell)

From the repository root:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DJANGO_DEBUG="1"
$env:DJANGO_SECRET_KEY="local-only-dev-key-change-me"
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

On macOS/Linux replace the Python path with `.venv/bin/python` and use `export DJANGO_DEBUG=1` / `export DJANGO_SECRET_KEY=local-only-dev-key-change-me`.

Open http://127.0.0.1:8000/admin/ and sign in with your local superuser. Create an Organization, Hospital, Branch, and Membership linking a user to the branch (admin or receptionist). Staff access to the patient API depends on explicit membership even for superusers. Use the React dashboard **Sign in** to access backend mode. Log out to return to synthetic demo mode.

## PostgreSQL (optional local development)

SQLite is enabled only in debug mode for simpler setup. To use PostgreSQL, copy `.env.example` to `.env`, change its local password, and run `docker compose up -d db` from the repository root. In the backend terminal set POSTGRES_HOST=127.0.0.1, POSTGRES_DB, POSTGRES_USER and POSTGRES_PASSWORD to match your .env, along with the Django environment variables shown above. Run migrate. Django does not automatically load .env.

## Architecture

- `backend/apps/accounts`: custom user and session authentication
- `backend/apps/organizations`: hierarchy and branch authorization
- `backend/apps/patients`: patient register and API
- `backend/apps/dashboard`: authorized summary endpoint
- `frontend`: responsive React/TypeScript dashboard and planned-module navigation
- `docs/DEVELOPMENT.md`: implementation checklist

For independent hospital customers, deploy separate application instances and databases. The current API scopes each request to a branch membership; admin access should be limited to trusted operators.

## Verification commands

Backend (using the development environment variables above): `python manage.py check`, `python manage.py makemigrations --check --dry-run`, `python manage.py test`. Frontend: `npm ci`, `npm run build`.

V0.1 provides an actual branch-scoped patient register and account/session foundation, not a completed clinical or billing system. Illustrative metrics are shown only in demo mode; unsupported live metrics are unavailable. Audit, MFA, deployment hardening, patient privacy controls, clinical workflows, integration tests and operational reviews remain necessary before production.
