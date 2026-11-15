# CuraSense Login / Signup Credentials

The app has no hard-coded frontend account. Accounts live in the PostgreSQL
`clinicians` table and passwords are stored only as bcrypt hashes
(`backend/app/security.py`). Sign in with an account created on the Signup
screen, or seed a local demo account with the command below.

## Local demo account

| Field | Value |
|---|---|
| Full name | M.Shah Nawaz |
| Email | `clinician@curasense.local` |
| Password | `CuraSense#2026` |

Create or reset it against the database configured in `backend/.env`:

```powershell
backend\venv\Scripts\python.exe backend\checks\seed_clinician.py
```

Use different values for a shared demo:

```powershell
backend\venv\Scripts\python.exe backend\checks\seed_clinician.py `
  --email "demo@curasense.local" `
  --password "Choose-A-Strong-Password" `
  --name "Dr. Demo"
```

Then open `http://localhost:5173/login` and use those credentials.

## Create an account through the UI

1. Open `http://localhost:5173/signup`.
2. Enter full name, email, password (at least 8 characters, at most 72 bytes)
   and confirm password.
3. The app calls `POST /auth/signup`, then signs in automatically.
4. A duplicate email returns HTTP 409 and shows
   “An account with this email already exists.”

## API equivalents

```http
POST /auth/signup
Content-Type: application/json

{
  "email": "clinician@curasense.local",
  "password": "CuraSense#2026",
  "full_name": "M.Shah Nawaz"
}
```

```http
POST /auth/login
Content-Type: application/json

{
  "email": "clinician@curasense.local",
  "password": "CuraSense#2026"
}
```

`POST /auth/login` returns a signed JWT and the clinician's public profile. The
frontend keeps the token in `sessionStorage` and sends it as
`Authorization: Bearer <token>` on patient list/detail requests. `POST
/auth/logout` is a client-side token discard because the JWTs are stateless.

## Required backend configuration

`backend/.env` (git-ignored) must contain a working `DATABASE_URL`:

```ini
DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/curasense_db
MODEL_STORAGE_PATH=ML/artifacts/models
JWT_SECRET=replace-with-a-long-random-string
ACCESS_TOKEN_MINUTES=480
```

Start from `backend/.env.example`. If `JWT_SECRET` is unset the API uses a
random per-process key, so every backend restart signs existing sessions out.

## Before sharing or deploying

Change the demo password, keep `backend/.env` out of version control, and use a
unique `JWT_SECRET`. This file contains development defaults only.
