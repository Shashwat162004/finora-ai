# Finora Studio cloud pilot

This separate snapshot of Studio 4.1 uses FastAPI and PostgreSQL. No data migrates from desktop. The payment and campus examples open the public Pages demos. A new deployment needs its own empty Neon project and a secret DATABASE_URL. Do not put credentials in files. The server creates studio_users, studio_sessions and datasets on startup. /health indicates process readiness only.

Use synthetic data only. Parsed data and account records are stored on the configured cloud database. The database operator can access them. Deleting a dataset removes it from active storage. Provider backups can persist. The browser retains a bearer token in memory for up to one hour. Local answers use the hosted server. Optional Groq requests send previewed text and a user-supplied key through the server to Groq. Use supported local questions to avoid provider calls.

Pilot defaults include 40 accounts, three files per account, 2 MiB per upload, 4 MiB parsed storage per account, 10,000 rows, 60 columns, 100,000 cells and one concurrent dataset operation. Shared sign-in and registration throttling allows 30 attempts per minute per process. There is no email verification or password recovery. Public registrations can exhaust slots. Restrict distribution to a small test group. Review abuse protection, retention, backups, access controls and dependency versions before handling sensitive data.

For local tests use Python 3.11+, install requirements.txt and httpx, and run python -m unittest test_cloud in this directory. Tests use an isolated temporary SQLite file. Verify PostgreSQL, networking and account separation on the hosted pilot before distribution. Future desktop updates do not automatically update this separate branch.
