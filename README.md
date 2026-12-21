# Hospital ERP — Medora V0.1

A development prototype for customizable, multi-branch hospital deployments. No real patient or employee data should be entered. Not production-ready.

## Open the dashboard without Vite on Windows

The repository includes a prebuilt browser preview for environments where the native Windows Node build tool is unavailable or blocked. It uses the same React source, but does not need npm, Rollup, or a change to Windows security settings.

From the **repository root** in VS Code PowerShell:

```powershell
py -m http.server 5173 --bind 127.0.0.1 --directory preview
```

Open http://127.0.0.1:5173. This static server supports **synthetic demo mode only**. If the Python launcher is unavailable, use `python` instead of `py`. Do not enter real patient data. No live hot reload; the preview must be rebuilt after source changes.

For live backend access instead, start Django with the development setup below, and open http://127.0.0.1:8000/ (Django serves the preview in DEBUG mode only). Create the authorized user and branch in Django admin, sign in to the dashboard, and use a branch administrator membership for editing departments and practitioners.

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
- `backend/apps/appointments`: branch-scoped 30-minute availability, booking and queue transitions
- `backend/apps/dashboard`: authorized summary endpoint
- `frontend`: responsive React/TypeScript dashboard and planned-module navigation
- `docs/DEVELOPMENT.md`: implementation checklist

For independent hospital customers, deploy separate application instances and databases. The current API scopes each request to a branch membership; admin access should be limited to trusted operators.

## Verification commands

Backend (using the development environment variables above): `python manage.py check`, `python manage.py makemigrations --check --dry-run`, `python manage.py test`. Frontend: `npm ci`, `npm run build`.

V0.1 provides an actual branch-scoped patient register, department and practitioner directories, and account/session foundation, not a completed clinical or billing system. Illustrative metrics are shown only in demo mode; unsupported live metrics are unavailable. Audit, MFA, deployment hardening, patient privacy controls, clinical workflows, integration tests and operational reviews remain necessary before production.

## Appointment workflow (development prototype)

Under **Appointments**, select a date (IST), open a future 30-minute slot as branch administrator, then book an existing patient as branch administrator or receptionist. The same doctor slot cannot have two active bookings; a patient cannot book two doctors for the same time. Cancellation frees the slot. On the visit date, authorized staff can check in, start a visit and mark it complete; these are administrative statuses, not clinical encounters. The preview uses synthetic samples; demo changes may reset when leaving the screen.

## OPD consultation workflow (prototype)

In Django admin, create a trusted clinical user with a **Clinician** membership for the applicable branch and a **Clinical assignment** connecting the user to the correct Practitioner. A branch administrator opens availability, and reception books and checks in a patient. Sign in as the assigned clinician and open **OPD** to start today's checked-in visit. Save measured vitals, clinical observations, clinician-entered medication instructions and requested tests. Finalizing locks the encounter against API edits and completes its appointment.

Clinical charts are restricted to assigned clinician accounts; receptionist, viewer, and branch-administrator roles cannot access the clinical API. Initial activity logs capture encounter details access and draft/finalization actions, not a complete versioned medical record or regulatory audit. Medication and lab entries are documentation only; there is no automated prescribing, clinical decision support, dispensing, or LIS processing. Encounter history is limited to the clinician's own assigned records (latest 100). Use fictional data only. Demo records are temporary and sample clinical visits are separate from demo appointments.

## IPD workflow (development prototype)

Open **IPD & Wards**. Branch administrators create wards, rooms and beds. Administrative staff can admit an existing patient to an available bed, identify the responsible practitioner, and transfer the patient to a different free bed. The system retains the allocation history. An occupied bed cannot be deactivated, and database constraints prohibit two active admissions for one registered patient and two active allocations of one bed.

For discharge, the responsible clinician signs in with a matching Clinical assignment and records authorization from the admissions table. Reception/branch administration then completes administrative discharge and releases the bed. This is recordkeeping—not an automated determination that discharge is appropriate. Nursing documentation, medical discharge summaries, billing clearance, bed cleaning cycles, emergency/ICU workflows and statutory validation remain pending. Wards, rooms and beds are create-only except for bed availability; changing structural identifiers after creation is intentionally unavailable. Use synthetic data until reviewed and validated.

## Pharmacy workflow (development prototype)

Create a branch **Pharmacist** membership in Django admin. Branch administrators and pharmacists can create a medicine catalogue (exact name including strength/form, unique code, stock unit), create batches with future expiry, and receive whole stock units against a receipt reference. Quantity is modified only by recorded stock movements; a new batch starts at zero. The stock ledger retains receipts and dispenses. Expiry on or before the current IST date is treated as unavailable; expired/inactive stock cannot be received or dispensed.

Only a branch pharmacist can see the minimal finalized clinician medication entries and record a dispensing event. The pharmacist must verify the prescriber instructions, exact matching product, stock units, intended quantity, batch and expiry. The API requires explicit verification, blocks mismatched products, duplicate issues and insufficient stock, and uses transactional stock updates. It never computes a dose or recommends a medicine. One full dispensing event per finalized entry is supported; partial dispensing, returns, structured ordered quantities, order amendments, procurement and billing are not implemented. Catalogue/batch identifiers are create-only. The prototype is not validated for actual dispensing; use fictional data only. Demo orders are independent synthetic samples and changes reset after leaving the screen.

## Laboratory workflow (development prototype)

A branch administrator creates the test catalogue. Assign staff separate **Lab technician** and **Pathologist** memberships in Django admin. After the clinician finalizes an OPD encounter with a request, the technician opens the Laboratory worklist, selects an exact catalogue test, records a unique sample identifier and enters the observed result. A different authorized pathologist reviews the data and approves it. Approved results are read-only through these endpoints. The assigned clinician can retrieve approved results in the Laboratory reports tab. The browser print / save-as-PDF report is explicitly marked for development use and is not an authenticated or signed medical report.

The software does not interpret results, set clinical reference intervals, flag critical values, or determine treatment. Structured analytes, specimen rejection/recollection, critical result notification, report correction/versioning, instrument integration, and validation of lab workflows remain pending. Use only fictional data. Demo requests are separate synthetic samples; changes reset when leaving the screen.
