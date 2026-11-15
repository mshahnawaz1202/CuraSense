# CuraSense Database Setup and Integration Guide

This guide explains how to install PostgreSQL, configure CuraSense, create the
schema, verify the connection, and integrate database operations with the
FastAPI backend.

The database used by CuraSense is **PostgreSQL 14 or newer**. The migration
runner creates these tables:

- `patient`
- `patient_state_record`
- `treatment_action_record`
- `treatment_recommendation_record`
- `clinicians`

Do not create these tables manually. The SQL files in
`backend/db/migrations/` are the source of truth.

## 1. Install PostgreSQL on Windows

1. Download PostgreSQL from <https://www.postgresql.org/download/windows/>.
2. Run the installer and select:
   - PostgreSQL Server
   - pgAdmin 4
   - Command Line Tools
3. During installation, remember:
   - the `postgres` superuser password;
   - the port, normally `5432`.
4. Open **SQL Shell (psql)** or pgAdmin and confirm that PostgreSQL is
   running.

To check the Windows service from PowerShell:

```powershell
Get-Service *postgres*
```

If the service is stopped, start the PostgreSQL service from **Services** or
from an elevated PowerShell window.

## 2. Create the Python environment

Run these commands from the repository root:

```powershell
py -m venv backend\venv
backend\venv\Scripts\python.exe -m pip install --upgrade pip
backend\venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

The `psycopg2-binary` package is the PostgreSQL driver used by the backend and
the migration scripts.

## 3. Configure `DATABASE_URL`

Create `backend\.env` and add a PostgreSQL connection URL:

```dotenv
DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/curasense_db
MODEL_STORAGE_PATH=ML/artifacts/models
JWT_SECRET=replace-with-a-long-random-secret
ACCESS_TOKEN_MINUTES=480
```

Replace `YOUR_PASSWORD` with the password created during PostgreSQL
installation. If the password contains characters such as `@`, `:`, `/`, or
`#`, URL-encode those characters.

Never commit `backend\.env`; it can contain a database password and signing
key. Environment variables already set in the process take precedence over
values in this file.

## 4. Create and migrate the database

From the repository root, list the migrations first:

```powershell
backend\venv\Scripts\python.exe backend\db\migrate.py --list
```

Apply all migrations:

```powershell
backend\venv\Scripts\python.exe backend\db\migrate.py
```

The runner will:

1. read `DATABASE_URL`;
2. connect to PostgreSQL;
3. create `curasense_db` if it does not exist and the configured role has
   `CREATEDB` permission;
4. execute the SQL files in filename order;
5. print the tables found in the `public` schema.

If the role cannot create databases, create it manually:

```powershell
createdb -U postgres -h localhost -p 5432 curasense_db
backend\venv\Scripts\python.exe backend\db\migrate.py
```

The migration files are idempotent, so rerunning the command is safe.

## 5. Verify the database

Run the schema verification script:

```powershell
backend\venv\Scripts\python.exe backend\db\verify_schema.py
```

It checks table names, columns, data types, constraints, foreign keys, the
25 seeded treatment actions, and a complete insert/read/delete round trip.
Successful output ends with:

```text
RESULT: PASS
```

To inspect the database directly:

```powershell
psql -U postgres -h localhost -p 5432 -d curasense_db
```

Useful SQL commands inside `psql`:

```sql
\dt
\d patient
\d patient_state_record
SELECT count(*) FROM treatment_action_record;
SELECT * FROM treatment_action_record ORDER BY action_id;
\q
```

## 6. Start the backend

From the repository root:

```powershell
backend\venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --port 8000
```

If the module path above is not available in the current Python setup, use the
backend directory as the working directory:

```powershell
Set-Location backend
venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Open:

- Health check: <http://localhost:8000/health>
- Interactive API documentation: <http://localhost:8000/docs>

The API does not connect to PostgreSQL at import time. Each request opens a
connection through `backend/app/db.py`, commits on success, rolls back on an
error, and closes the connection.

## 7. How the application integrates with PostgreSQL

The integration has three layers:

1. `backend/app/db.py`
   - loads `DATABASE_URL`;
   - creates PostgreSQL connections;
   - manages commit, rollback, and close behavior.
2. `backend/app/repository.py`
   - contains parameterized SQL queries;
   - inserts and reads patients, states, actions, and recommendations.
3. `backend/app/main.py` and route modules
   - validate HTTP input;
   - call repository functions;
   - convert database errors into API responses.

For example, `POST /patient-states` follows this flow:

```text
HTTP JSON request
  -> Pydantic validation
  -> get_connection()
  -> repository.get_or_create_patient()
  -> repository.insert_state()
  -> transaction commit
  -> JSON response containing state_id
```

You can test the integration with PowerShell:

```powershell
$body = @{
  patient_id = 1001
  map_value = 62.5
  heart_rate = 108
  lactate = 3.2
  urine_output = 22.0
  creatinine = 1.4
  timestamp = "2026-11-15T12:00:00Z"
} | ConvertTo-Json

Invoke-RestMethod `
  -Uri http://localhost:8000/patient-states `
  -Method Post `
  -ContentType "application/json" `
  -Body $body
```

Use the returned `state_id` to request a recommendation:

```powershell
$body = @{ state_id = 1 } | ConvertTo-Json

Invoke-RestMethod `
  -Uri http://localhost:8000/recommendations `
  -Method Post `
  -ContentType "application/json" `
  -Body $body
```

The state must exist before a recommendation can be created. A state can have
only one recommendation.

## 8. Adding a new database feature

When a feature needs a schema change:

1. Add a new numbered SQL file, for example
   `backend/db/migrations/005_audit_events.sql`.
2. Make the migration safe to rerun with `IF NOT EXISTS` where appropriate.
3. Add or update repository functions in `backend/app/repository.py`.
4. Call the repository functions from a route or service.
5. Run:

```powershell
backend\venv\Scripts\python.exe backend\db\migrate.py
backend\venv\Scripts\python.exe backend\db\verify_schema.py
```

Do not put SQL with user input directly into route handlers. Always use
parameter placeholders:

```python
cur.execute(
    "SELECT patient_id, source_id FROM patient WHERE patient_id = %s",
    (patient_id,),
)
```

Do not build SQL by concatenating request values. Parameterized queries prevent
SQL injection and correctly handle PostgreSQL values.

For a write operation, keep related statements in one connection so they share
one transaction:

```python
with get_connection() as conn:
    with conn.cursor() as cur:
        # repository calls and parameterized SQL go here
        ...
```

Returning from the `with get_connection()` block commits the transaction.
Raising an exception rolls it back.

## 9. Back up and restore

Create a backup:

```powershell
pg_dump -U postgres -h localhost -p 5432 -Fc curasense_db `
  -f curasense_db.backup
```

Restore into a database:

```powershell
createdb -U postgres -h localhost curasense_db_restore
pg_restore -U postgres -h localhost -d curasense_db_restore `
  curasense_db.backup
```

Do not include raw MIMIC data or database backups in Git.

## 10. Troubleshooting

### `DATABASE_URL is not set`

Confirm that `backend\.env` exists and contains `DATABASE_URL`, or set it in
the current PowerShell session:

```powershell
$env:DATABASE_URL = "postgresql://postgres:YOUR_PASSWORD@localhost:5432/curasense_db"
```

### Connection refused

Check that PostgreSQL is running and that the host and port in
`DATABASE_URL` are correct.

### Password authentication failed

Verify the PostgreSQL username and password. If the password contains reserved
URL characters, encode them before placing them in `DATABASE_URL`.

### Database does not exist

Create it manually with `createdb` as shown in Section 4, then rerun the
migration command.

### Migration fails

Read the migration filename and PostgreSQL error printed by the runner. Fix the
SQL or database permissions, then rerun the migration. Earlier migrations are
safe to reapply.

### API starts but database requests fail

Run `verify_schema.py` first. If it passes, check the API process is using the
same `backend\.env` and Python environment as the migration command.

