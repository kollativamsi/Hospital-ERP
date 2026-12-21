# Hospital ERP — V0.1 development tracker

## Week 1 foundation
- [x] Modular Django + REST framework project
- [x] Custom user and session authentication with CSRF
- [x] Organization, hospital, branch and branch membership models
- [x] Branch-scoped patient CRUD (create, read, update; deletion intentionally unavailable)
- [x] Dashboard summary API (patient, appointments and bed occupancy)
- [x] Responsive React/TypeScript premium navigation shell
- [x] Synthetic demo dashboard, patient list, search and registration
- [x] Placeholder screens for planned ERP modules
- [x] Initial migrations and backend isolation tests
- [x] PostgreSQL environment configuration and local development documentation

## Next implementation tasks
- [x] Department and practitioner models, branch-scoped API and directory screens
- [x] Authorized hospital branch directory
- [x] Prebuilt local browser preview (Windows-compatible; no native Node addon execution)
- [x] Add dated doctor availability, fixed 30-minute appointment slots and conflict checks
- [x] Appointment calendar, booking, cancellation and administrative queue transitions
- [ ] Add recurring schedules, holidays and rescheduling
- [ ] Add organization-level UHID and duplicate-patient governance
- [ ] Add patient clinical consent, audit trails and retention controls
- [ ] Add granular role permissions and MFA; harden authentication with rate limiting
- [x] OPD clinician assignment, checked-in worklist, draft clinical encounters, measured vitals and clinical notes
- [x] Clinician-recorded medication and lab request entries; read-only finalized records
- [x] Initial encounter detail access and action logs
- [ ] Clinical amendment/version history, patient longitudinal record, signed prescription export, pharmacy and LIS integration
- [x] IPD wards, rooms, beds, admissions, allocation history and clinician-authorized administrative discharge
- [ ] IPD nursing notes, treatment records, discharge summary and billing clearance
- [ ] Billing and payments with financial controls
- [x] Pharmacy catalogue, batch stock, expiry tracking, receipt ledger and pharmacist-only finalized-order dispensing
- [ ] Structured prescription quantities, partial dispensing, returns, stock reconciliation and pharmacy billing
- [x] Laboratory test catalogue, finalized OPD test requests, sample tracking, result entry and separate approval
- [x] Approved report view with browser print/PDF prototype and assigned clinician retrieval
- [ ] Structured analytes, reference ranges, critical-result review, sample rejection/recollection, corrected reports and instrument integration
- [ ] Radiology and inventory
- [ ] HRMS, payroll, procurement, insurance and accounting
- [ ] Secure deployment, PostgreSQL integration tests, accessibility and end-to-end tests
- [ ] Hospital stakeholder validation, privacy and security review before any real data

## Design decisions
Modular monolith with separately deployed databases for unrelated clients. The prototype uses branch-level patient registration; eventual cross-branch patient identity must be explicitly designed and authorized. The UI uses custom CSS and Lucide icons rather than Tailwind at this stage. Demo-mode data is temporary and is never transmitted to Django. Backend mode uses Django sessions and branch memberships; unimplemented modules do not fabricate live data.
