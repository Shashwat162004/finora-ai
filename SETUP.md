# Finora AI · Windows setup

## Already using Desktop 4.3?

Open **Finora AI** from the desktop. The Python icon belongs to the control window. **X** minimizes it. **Stop Finora** shuts down the server. Closing the browser leaves it running.

The dashboard opens at [127.0.0.1:8020/app](http://127.0.0.1:8020/app). If the browser reports a refused connection, reopen the shortcut and check [health](http://127.0.0.1:8020/health) for `"desktop": true`. Check `%LOCALAPPDATA%\FinoraAI\desktop.log` for startup errors. This setup uses the existing generated snapshot and needs no running Docker or PostgreSQL service.

## Starting from a fresh clone

For a quick tour, open the [payments demo](https://shashwat162004.github.io/finora-ai/) or [campus case study](https://shashwat162004.github.io/finora-ai/campus.html). To run the full project, generate the synthetic snapshot once using steps 1–3. Then choose a launch mode in step 4. Use Windows PowerShell in the repository root with Python 3.13 and Tk support.

## 1. Prepare the environment

Install Python, Pipenv, Git and PostgreSQL with pgAdmin. Start PostgreSQL.

```powershell
git clone https://github.com/Shashwat162004/finora-ai.git
Set-Location finora-ai
pipenv sync --dev
pipenv run python -m pip install defusedxml
```

Skip cloning if you have a working copy. The extra package supports safe XML parsing for spreadsheets. Generated data and reports are excluded from Git. Docker also needs those local files, so complete the initial setup before starting Compose.

## 2. Create an isolated database

Use a fresh local PostgreSQL instance or check that the database and role names are unused. In pgAdmin, as a database administrator, create the database `finora_ai`. Under Login/Group Roles create `finora_loader`, enable login and set a unique password. Leave all elevated privileges disabled. Open Query Tool on **finora_ai** and run [setup/schema.sql](setup/schema.sql).

Create a local `.env` file next to `run_pipeline.py`. Substitute your own password. Keep this file out of Git.

```dotenv
FINORA_DB_PORT=5432
FINORA_DB_PASSWORD='replace_with_your_local_password'
```

The host application uses 127.0.0.1. The optional GROQ_API_KEY is only needed for remote summaries. Local report queries work without it. Enabling Groq can send the question and selected report evidence to the provider. Use synthetic data only.

## 3. Generate the demo snapshot

Run each command separately. Stop if a command fails. The generator runs once and refuses to overwrite an existing raw snapshot.

```powershell
pipenv run python src/data_ingestion/generate_transactions.py
pipenv run python run_pipeline.py
pipenv run python src/analytics/financial_analytics.py
pipenv run python src/machine_learning/train_fraud.py
pipenv run python src/machine_learning/segment_customers.py
pipenv run python src/machine_learning/forecast_payments.py
pipenv run python src/machine_learning/explain_fraud.py
pipenv run python finora_reports.py
```

Expect 5,000 customers and 99,000 cleaned payment attempts. Excel and PDF files appear under `reports/exports/`. Only load model files you generated locally. The standalone HTML dashboard is optional and can be generated with `pipenv run python src/visualization/dashboard.py`.

## 4. Choose a launch mode

### Desktop on port 8020

Check that `data/processed/clean_transactions.csv` and `reports/analytics/dashboard.json` exist. The launcher writes diagnostics to a local directory. Create it once for a source checkout.

```powershell
New-Item -ItemType Directory -Force -Path "$env:LOCALAPPDATA\FinoraAI" | Out-Null
pipenv run python Finora.pyw
```

Register a local viewer and open **My data**. See the [dataset guide](STUDIO.md) for sample imports. Desktop stores accounts and datasets under `%USERPROFILE%\.finora\desktop`. Other launch modes use separate storage.

For analyst access to the synthetic payments demo, run this in another PowerShell terminal at the project root. Replace `demo_user` with your registered username, then sign in again.

```powershell
pipenv run python -c "import os; os.environ['FINORA_NATIVE']='1'; import finora_auth; finora_auth.set_role('demo_user','analyst')"
```

### PostgreSQL development server on port 8000

```powershell
pipenv run python -m uvicorn finora_web:app --host 127.0.0.1 --port 8000
```

Open [the app](http://127.0.0.1:8000/app), [health check](http://127.0.0.1:8000/health) or [API docs](http://127.0.0.1:8000/docs). Register a viewer with a 3–32 character username using lowercase letters, digits and underscores and a unique 15–128 character password. In a second terminal, substitute the registered username for `demo_user` below.

```powershell
pipenv run python finora_auth.py demo_user analyst
```

Sign in again after changing roles. Viewers see summaries, segments, risk metrics and forecasts. Analysts also see detailed analytics, individual payment explanations and Copilot. Try `Report: Compare customer segments` or `Payments in January 2026`.

Accounts persist in the user's home directory under `.finora`. The local app uses Argon2 password hashes and 30-minute bearer tokens. A role change invalidates that user's old tokens. A server restart invalidates all tokens. Run one process for this demo. Keep it on localhost.

## 5. Run the tests

The following focused suites use test data and temporary storage. They can run after step 1 without a running PostgreSQL service.

```powershell
pipenv run python -m unittest discover -s tests -p test_import43.py -v
pipenv run python -m unittest discover -s tests -p test_studio.py -v
pipenv run python -m unittest discover -s tests -p test_campus.py -v
```

For the full synthetic payment snapshot, start PostgreSQL and run these checks after generating the reports.

```powershell
pipenv run python -m unittest discover -s tests -p test_finora.py -v
pipenv run python benchmark_finora.py
```

The suite expects the original seeded data, reports and a reachable host PostgreSQL instance. It uses temporary accounts and temporary exports. The benchmark only measures repeated analytics JSON reads.

## 6. Optional Docker Desktop run

With Docker Desktop running in Linux container mode, run these commands after the host snapshot is ready.

```powershell
pipenv run python finora_docker.py
pipenv run python finora_docker.py status
```

The database and web services should become healthy. A seed exit code of 0 means the import finished. Open [the Docker app](http://127.0.0.1:8019/app) and register a separate account. Run `pipenv run python finora_docker.py analyst` to promote it, then sign in again. The helper creates separate credentials outside the repository. Keep them private. The database uses a separate volume. Saved reports are mounted read-only.

Run `pipenv run python finora_docker.py logs` for diagnostics or `pipenv run python finora_docker.py stop` to stop the stack and retain data. After changing finora.html, rerun the build command to update the container. The Docker demo defaults to local Copilot answers.

## Troubleshooting

| Symptom | Check |
|---|---|
| 401 | Sign in again after a restart, role change or expiry. |
| 403 | Confirm the account role in the correct environment. |
| 503 | Check the health endpoint, local credentials and the relevant report files. |
| Export permission error | Close the existing spreadsheet or PDF and rerun the export. |
| Public demo differs from local data | The committed docs/index.html has its own snapshot. It does not query your laptop. |
