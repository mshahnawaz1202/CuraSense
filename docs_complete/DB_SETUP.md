# Database setup and upgrade for the final milestone

**Done.** The repository includes a PostgreSQL migration runner, eight baseline SQL migration files through 008 and a schema verifier. Follow the [original installation guide](../docs/DB_SETUP.md) for PostgreSQL, Python and local credentials. [Migration files](../backend/db/migrations/)

## Remaining upgrade procedure

1. Prepare a fresh development database and a separate copy of a populated milestone database. Back up the latter and verify it restores to a disposable database. Point DATABASE_URL at the intended test database before running any migration.
2. Add migrations following 008 for the proposed assessment, simulation, evaluation and session records. Define foreign keys and uniqueness, indexes for recommendation/state lookups and ordered simulation reads. Preserve existing identifiers. The [database design](4.%20DATABASE.md) specifies how to handle older rows.
3. From the repository root with the backend environment active, list, apply and verify migrations on each test database.
   
   ~~~powershell
   python backend/db/migrate.py --list
   python backend/db/migrate.py
   python backend/db/verify_schema.py
   ~~~
4. Extend the verifier for the new tables and relationships. Confirm it finds all 25 seeded actions. Check that the old state and recommendation counts and identifiers survive the upgrade, then write and read one complete new assessment.
5. Repeat the migration to check rerun behavior. Exercise failed writes and concurrent retries. Read a multi-step trajectory in order, check its owner through the initial state, and retrieve an evaluation by model version.

**Acceptance.** Retain the migration list, schema verification output and sanitized round-trip results for both database paths. If the upgrade fails, preserve error details, restore the test copy and correct the migration before applying it to a shared database.
