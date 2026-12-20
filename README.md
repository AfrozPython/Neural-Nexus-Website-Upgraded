# Neural Nexus AI Institute — AI Manual Library & Admin Management Platform

A full-stack, responsive educational web platform built with **FastAPI**, **SQLite**, **Jinja2**, **OpenPyXL**, and **ReportLab**, featuring a clean pure-white visual identity (`#FFFFFF`, `#F5F7FA`, `#14213D`, `#2563EB`, `#7C3AED`, `#06B6D4`).

## Key Capabilities

- **Public Website & Homepage (`/`)**: Hero, About the Institute, all AI & Data Science programs, featured downloadable manuals, student registration/enquiry form, and contact information (`9717466928`).
- **Manual Library (`/manuals`)**: Browse manuals across all **20 seeded subject categories**, search by keyword, filter by category/level, sort by latest/popular/title/pages, inspect detailed descriptions, and download PDFs through a mandatory registration gate.
- **Student Registration & Enquiry System**: Generates unique enquiry IDs (`ENQ-YYYYMMDD-XXXXXX`), prevents accidental duplicate submissions, stores records permanently in SQLite, and exports filtered leads to Excel (`.xlsx`).
- **Gated PDF Download System**: Clicking **Download PDF** collects visitor Name, Mobile, and Email, records the download separately from enquiries (`DWN-YYYYMMDD-XXXXXX`), and issues a short-lived, single-use authorization token so PDFs cannot be bypassed directly.
- **Secure Admin Portal (`/admin/login`)**: Salted `scrypt` password hashing, server-side session cookies (`HttpOnly`, `SameSite=Lax`, configurable `Secure`), CSRF protection, inactivity session timeout, login lockout after repeated failures, mandatory first-login password change, and full audit logging.
- **Admin Dashboard (`/admin`)**:
  - KPI cards and interactive offline-ready SVG charts (daily/monthly downloads, top manuals, category interest, enquiries by course).
  - Full Manual CRUD (upload PDF, auto-generated or custom cover image, replace PDF/cover, publish/unpublish, delete while preserving historical records).
  - **Quick Description Management**: Update any manual's short and detailed descriptions immediately without re-uploading its PDF.
  - Student Enquiry Management, Manual Download Analytics, Excel exports (`.xlsx`), Category Management, live Website Content Management (CMS), and one-click SQLite Database Backup.

## Quick Local Setup

### Option 1: Windows
1. Double-click **`START.bat`** to create a virtual environment, install dependencies, start the server on `http://127.0.0.1:8000`, and open the browser.
2. Double-click **`STOP.bat`** when you want to shut the server down.

### Option 2: Linux / macOS / Manual CLI
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python3 run.py
```
Open:
- Public site: `http://127.0.0.1:8000`
- Manual Library: `http://127.0.0.1:8000/manuals`
- Admin Login: `http://127.0.0.1:8000/admin/login`

## Initial Admin Setup (One-Time)
Configure your initial admin username and password in `.env` (defaults in `.env.example`: `Admin` / `Afroz@123`). These credentials are seeded **once** into SQLite as a salted `scrypt` hash and are never placed in frontend HTML, JavaScript, or API responses. On first login, you are required to set a strong new password.

## Running Automated Verification
```bash
python3 test_workflows.py
```
Verifies all 15 end-to-end workflows including enquiries, duplicate prevention, login, mandatory password change, PDF upload/replacement/deletion, description updates without re-upload, gated PDF downloads, analytics, Excel export, unauthorized route protection, and persistence across restart.
