# FINORA Studio • Local edition

Use this upgrade with the existing FINORA Docker project. It adds a personal workspace to the local web application. The public Pages site and original demo reports remain separate.

## Windows setup

1. Keep Finora-Studio.zip in Downloads. Open the VS Code PowerShell terminal at the repository root.
2. Run the installer with Python 3.10 or later. It copies only the listed project files and backs up changed files outside Git under your user folder in .finora/studio-backups. Custom edits to replaced files need to be merged from that backup.
3. Start Docker Desktop and run these commands one at a time.

```powershell
python "$env:USERPROFILE\Downloads\Finora-Studio.zip"
python finora_docker.py
python finora_docker.py status
```

Once db and web are healthy, open [the local app](http://127.0.0.1:8019/app), refresh with Ctrl+Shift+R and sign in. A seed exit code of 0 is expected. Use the same Docker account as before. New viewers can manage their own datasets. Analyst privileges apply to the separate payments demo.

If the web container fails, check `python finora_docker.py logs`. The Docker build installs openpyxl and defusedxml. For host Python also install the packages in deploy/requirements.txt and the original project dependencies. Use Python 3.11 or later for the app.

## First run

Open **My data → Load sample sales**. Choose amount, region, date and ₹. Leave all statuses included. Enable trimming and duplicate removal. Keep negative amounts, exclude blank amounts and review changes. Save and open the dashboard.

| Check | Expected |
|---|---:|
| Original rows | 256 |
| Exact duplicates removed | 1 |
| Missing amounts excluded | 1 |
| Kept rows | 254 |
| Total including the refund | ₹5,52,463 |
| IQR flags | 2 |
| Calendar days | 84 |

Try **Top product**, **Best day**, **Daily change** and **Forecast**. Apply the West filter and check for 84 records. The demo files in examples contain the same synthetic rows in three formats.

## Upload contract

- Use non-sensitive UTF-8 CSV with a header and comma, semicolon or tab delimiters, a flat JSON array of objects, or a single values-only XLSX sheet. No formulas, embedded documents, macros or external links. Export the desired sheet as CSV if needed.
- Limit each file to 10 MiB, 100,000 data rows, 100 columns, 1.2 million cells, 2,048 characters per cell and 100 characters per unique header. Expanded XLSX content is limited to 32 MiB. Use a simple file name.
- Uploaded tables are saved immediately. The original parsed values are kept so you can reconfigure analysis. Formatting, Excel styling and original file bytes are not preserved. Keep your source files.
- Each account can store 15 parsed tables totalling 80 MiB. Open, reconfigure or delete them from My data. The latest saved mapping is retained. Temporary search and dashboard filters reset when you reopen the file.
- Select one numeric measure or count rows. Pick a group and date as needed. A status field can limit analysis to one value such as Paid. Suggestions use sample values and header names. Verify all assignments, particularly IDs, amounts in paise, dates and status.
- Use the same unit throughout the selected measure. Currency symbols are labels and do not convert currencies or scale paise. Decimal point notation supports up to eight decimal places. Dates use ISO or slash dates with the chosen day/month order. Time of day is dropped. Dates keep their recorded calendar day.
- Blank records are discarded. Optional deduplication compares all fields after optional trimming, before type conversion. Other statuses, invalid dates, nonnumeric measures and optional negatives are excluded in that order. Blank amounts may instead be filled with the median of retained valid numbers. Source record numbering starts at 1 after the header. Quality counts and exclusions describe the full file. IQR flags and forecasts use the filtered view.
- If the measure is missing, row count can still be useful. Group by product, merchant, region or customer. A text-only table cannot support revenue prediction without a numeric measure.

## Results and limitations

The chart shows up to 90 recent observed dates. Groups rank by total, showing up to 12. Search affects the preview table only. Clean CSV and Excel include every filtered row. Excluded CSV covers the full file. Text that could run as a spreadsheet formula is prefixed with an apostrophe. Excel includes totals, cleaned rows, group leaders, recent days, all outlier flags, cleaning counts and forecast. Print / PDF uses the browser print dialog for the selected tab.

Dataset Copilot is a local question matcher with computed answers. Ask for totals, the top group, a named column such as Top product, best day, last daily change, forecast, duplicates or outliers. Use filters for subsets. It does not generate SQL or send uploaded records to a model. Existing Groq features remain separate on the synthetic demo. Outliers use 1.5 × IQR with at least eight numeric observations. Investigate flags manually.

Forecasting requires at least 35 consecutive dates. Weekly repeat, the trailing 28-day mean and ridge regression with weekday and time features compete on the penultimate week. The last week measures held-out daily mean absolute error. The selected method refits on all observations to project seven calendar days. Future estimates can be negative or fractional. Results are exploratory, especially with short histories, imputation or incomplete periods.

## Storage and operations

The authenticated FastAPI routes use owner and dataset ID together. The SQLite file datasets.sqlite3 sits next to users.sqlite3 in the existing local accounts volume. Deleting a dataset removes its entry. Downloads and external backups must be managed separately. The installer never moves the database. Preserve the Docker accounts volume. Do not run docker compose down -v unless you intend to erase local volumes.

Run tests against the original configured local test setup with the synthetic PostgreSQL data. The Studio tests alone use a temporary user database.

```powershell
python -m unittest discover -s tests -p test_studio.py -v
```

To revert changed project files, replace BACKUP-ID with the ID printed by the installer, then rebuild Docker. Restore also creates a backup of the current version. This does not remove uploaded data.

```powershell
python "$env:USERPROFILE\Downloads\Finora-Studio.zip" restore BACKUP-ID
python finora_docker.py
```

Keep this single-process build on localhost. Data is unencrypted at rest at application level. Local machine administrators can read files. Before using real customer data or offering hosted accounts, arrange an independent security and privacy review, encryption and managed secrets, isolated upload processing, organization-level authorization, MFA, retention and deletion policies, backup restore tests, monitoring, load testing, dependency review and model validation on representative data. The current app is a local pilot.
