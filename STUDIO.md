# Finora Studio · Desktop 4.3

Open [Finora Desktop](http://127.0.0.1:8020/app) after starting the [Python launcher](SETUP.md). Sign in and choose **My data**. Both viewers and analysts can work with their own imports.

## Check a sales file

Select **Load sample sales** or import [sample_sales.csv](examples/sample_sales.csv). Choose amount, region, date and ₹. Include all statuses, trim whitespace and remove exact duplicates. Keep negative amounts so the refund stays in the total. Exclude blank amounts. Review changes, then save and open the dashboard.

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

## Review the mapping

- For existing uploads, choose **Configure → Use suggested fields** to preview new suggestions. Confirm the measure, grouping, date and unit. Your saved configuration changes only after you save.
- For order-level sales analysis, try **Total Revenue**, **Item Type** and **Order Date**. Adding unit prices across orders generally gives a misleading result.
- A value like `9/29/2011` supports month first. A value like `29/9/2011` supports day first. When evidence conflicts, standardize the source to YYYY-MM-DD. One order applies to the whole column.
- If cleaning excludes at least 10% of rows, saving requires confirmation in the dashboard. Check **First exclusions** and download rejected records. Keep valid refunds unless your analysis intentionally excludes them.

## Replay or watch a file

From a saved dataset, open **Live view**. The sidebar's **Demo replay** uses synthetic payments.

| Mode | What changes | What stays saved |
|---|---|---|
| Replay saved rows | The chart, count, sum and average advance through filtered rows by date, then source order. Without dates, replay follows source order. | The imported snapshot |
| Watch file | Desktop Chrome or Edge checks the selected file's modification time and size about every five seconds. Finora parses a changed file again. | The imported snapshot |

Select the same filename with matching columns. If the editor replaces the file, you may need to select it again. Leaving Live view stops monitoring. Reimport a changed file to save a new snapshot. This is file polling, so it can miss changes between checks.

## Upload contract

- Use non-sensitive UTF-8 CSV with a header and comma, semicolon or tab delimiters, a flat JSON array of objects, or a single values-only XLSX sheet. No formulas, embedded documents, macros or external links. Export the desired sheet as CSV if needed.
- Limit each file to 10 MiB, 100,000 data rows, 100 columns, 1.2 million cells, 2,048 characters per cell and 100 characters per unique header. Expanded XLSX content is limited to 32 MiB. Use a simple file name.
- Uploaded tables are saved immediately. The original parsed values are kept so you can reconfigure analysis. Formatting, Excel styling and original file bytes are not preserved. Keep your source files.
- Each account can store 15 parsed tables totalling 80 MiB. Open, reconfigure or delete them from My data. The latest saved mapping is retained. Temporary search and dashboard filters reset when you reopen the file.
- Select one numeric measure or count rows. Pick a group and date as needed. A status field can limit analysis to one value such as Paid. Suggestions use column values and header names. Verify all assignments, particularly IDs, amounts in paise, dates and status.
- Use the same unit throughout the selected measure. Currency symbols are labels and do not convert currencies or scale paise. Decimal point notation supports up to eight decimal places. Dates use ISO or slash dates with the chosen day/month order. Time of day is dropped. Dates keep their recorded calendar day.
- Blank records are discarded. Optional deduplication compares all fields after optional trimming, before type conversion. Other statuses, invalid dates, nonnumeric measures and optional negatives are excluded in that order. Blank amounts may instead be filled with the median of retained valid numbers. Source record numbering starts at 1 after the header. Quality counts and exclusions describe the full file. IQR flags and forecasts use the filtered view.
- If the measure is missing, row count can still be useful. Group by product, merchant, region or customer. A text-only table cannot support revenue prediction without a numeric measure.

## Results and limitations

The chart shows up to 90 recent observed dates. Groups rank by total, showing up to 12. Search affects the preview table only. Clean CSV and Excel include every filtered row. Excluded CSV covers the full file. Text that could run as a spreadsheet formula is prefixed with an apostrophe. Excel includes totals, cleaned rows, group leaders, recent days, all outlier flags, cleaning counts and forecast. Print / PDF uses the browser print dialog for the selected tab.

Dataset Copilot is a local question matcher with computed answers. Ask for totals, the top group, a named column such as Top product, best day, last daily change, forecast, duplicates or outliers. Use filters for subsets. Optional Groq drafts are separate. Review the proposed text because it can contain figures, dates and group names. Only send approved information. Outliers use 1.5 × IQR with at least eight numeric observations. Investigate flags manually.

Forecasting requires at least 35 consecutive dates. Weekly repeat, the trailing 28-day mean and ridge regression with weekday and time features compete on the penultimate week. The last week measures held-out daily mean absolute error. The selected method refits on all observations to project seven calendar days. Future estimates can be negative or fractional. Results are exploratory, especially with short histories, imputation or incomplete periods.

## Storage and operations

Desktop stores `users.sqlite3` and `datasets.sqlite3` in `%USERPROFILE%\.finora\desktop`. Stop Finora before backing up both files together. Keep backups outside the repository. Access checks use both owner and dataset ID. Docker and browser demos do not synchronize changes with the desktop.

Keep this single-process build on localhost. Data is unencrypted at rest at application level. Local machine administrators can read files. Before using real customer data or offering hosted accounts, arrange an independent security and privacy review, encryption and managed secrets, isolated upload processing, organization-level authorization, MFA, retention and deletion policies, backup restore tests, monitoring, load testing, dependency review and model validation on representative data. The current app is a local pilot.
