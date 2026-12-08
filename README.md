# Vaulture

A simple password manager web app built with Django.

## Core Feature: Credential Storage

Users save their website **logins** and **secure notes** in a personal vault.

- Each user unlocks their vault with one **master password**.
- The username, password, URL and notes are **encrypted** (AES-256-GCM) before they are saved.
- Customers can **add, view, edit and delete** their own entries.
- Admins see user totals and the account list, but **never** vault contents.
- The master password **cannot be recovered**. If it is lost, the vault cannot be read.

## Setup Steps

1. Clone the repo:
   ```
   git clone https://github.com/Jillian-Oledan/Vaulture-Oledan-JillianBritney-G02.git
   cd Vaulture-Oledan-JillianBritney-G02
   ```
2. Create and activate a virtual environment:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   ```
3. Install the packages:
   ```
   pip install -r requirements.txt
   ```
4. Copy `.env.example` to `.env`. For local use, keep `DJANGO_DEBUG=True`.
5. Create the database tables:
   ```
   python manage.py migrate
   ```
6. Create the test accounts (see **Test Accounts** below):
   ```
   python manage.py ensure_test_accounts
   ```
7. Start the server and open http://127.0.0.1:8000:
   ```
   python manage.py runserver
   ```

## How to Run the Tests

```
python manage.py test
```

- There are **17 tests**. They cover valid input, invalid input, login required, and blocked access to another user's entries.
- Tests use a temporary database, so your real data is safe.
- All tests should show **OK**.

## Deployment Link

**https://vaulture-app.onrender.com/**

The site is on free hosting. If it was idle, the first load can take about a minute.

## Test Accounts

Test passwords only.

| Role | Login | Password |
|---|---|---|
| Admin | `admin1` | `VaultDemo-2026!` |
| Customer | `customer1@example.com` | `VaultDemo-2026!` |
| Customer | `customer2@example.com` | `VaultDemo-2026!` |

## Deployment Steps

Hosted on **Render** with a **Supabase** (PostgreSQL) database.

1. **Database:** In Supabase, copy the **Session pooler** connection string (port 5432).
2. **Web service:** In Render, create a **New Web Service** from the `main` branch.
   - Build command: `./build.sh`
   - Start command: `gunicorn YOURPROJECT.wsgi:application --workers 1 --threads 2 --timeout 120`
   - Instance type: Free
3. **Environment variables** (set in Render, never in the code):

   | Key | Value |
   |---|---|
   | `DJANGO_SECRET_KEY` | a long random value |
   | `DATABASE_URL` | the Supabase Session pooler string |
   | `DJANGO_ALLOWED_HOSTS` | `.onrender.com` |
   | `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://*.onrender.com` |

4. **Deploy:** `build.sh` installs the packages, runs `collectstatic` and runs `migrate` on every deploy.
5. **Test accounts:** Run once from your computer, with `DATABASE_URL` in your `.env` pointing to Supabase:
   ```
   python manage.py ensure_test_accounts
   ```
6. **Check:** Open the link, log in with a test account, and add an entry.
