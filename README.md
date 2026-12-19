# Finora AI · Desktop 4.3

Finora is a Python desktop app for exploring spreadsheets and investigating unusual changes. Import a file, check which rows count, then trace a spike back to individual records. A separate synthetic payments example shows how the data pipeline, SQL queries and machine learning models work together.

[Try the campus case study](https://shashwat162004.github.io/finora-ai/campus.html) · [Explore payments](https://shashwat162004.github.io/finora-ai/) · [Windows setup](SETUP.md) · [Dataset guide](STUDIO.md)

The browser demos run on embedded synthetic data. Use **My data** on the desktop for file imports, cleaning, replay and file monitoring.

![Finora Studio sales dashboard with a daily trend and regional breakdown](media/Dashboard.png)

## A two-minute investigation

**Which building drove the increase in electricity use?** The answer depends on the comparison.

| Question | Result | Evidence |
|---|---|---|
| What changed on July 27? | Labs contributed 90.5% of the increase | 925 kWh against a mean of 355.75 kWh on the previous four Mondays |
| What changed in the last week? | The Library contributed 89 of 120 extra kWh | August 24–30 compared with August 17–23 |
| Which building used the most over 91 days? | Hostels | 39,455 of 113,710 kWh |

Open `docs/campus.html` offline or try the browser demo. These synthetic readings show where usage changed. Confirming a cause would require meter checks and operating records.

### Reproduce it on desktop

1. Import [Campus-Energy.json](examples/Campus-Energy.json) under **My data**. Select **energy_kwh**, **building** and **reading_date**.
2. Remove exact duplicates, exclude blank measurements and exclude negatives for this example. Review the three excluded records before saving. Expect **364 readings** totaling **113,710 kWh**.
3. Open **Compare & investigate**. Compare the last seven days, then inspect the July 27 peak. The Library leads the weekly increase. Labs explain most of the single-day spike.
4. Open **Live view** to replay those readings in date order. **Watch file** checks a selected source file for saved changes about every five seconds. It leaves the stored dataset unchanged.

## Why check the dates first?

A month-first sales file can lose every row where the day exceeds 12 if it is read day first. Worse, dates like `09/12/2011` can silently switch months. The [regression test](tests/test_import43.py) reproduces a case where only 508 of 1,330 rows survive the wrong setting. With month first, all 1,330 survive and September 12 stays in September.

Finora counts evidence across the column, prompts for unclear date orders and asks for confirmation when cleaning excludes at least 10% of the file. For sales totals, the suggested measure favors total revenue over unit price. Always check the units and a few source rows.

## Architecture

```mermaid
flowchart TD
  U["CSV, XLSX or JSON"] --> S["Studio parser and cleaning rules"]
  S --> L[("SQLite uploads and mappings")]
  L --> A["FastAPI on localhost"]
  P["Synthetic payment CSVs"] --> V["Validate and transform"]
  V --> D[("PostgreSQL pipeline")]
  V --> C["Clean payment CSV"]
  C --> I[("In-memory SQLite at desktop startup")]
  I --> A
  D --> R["Saved analytics and model reports"]
  C --> R
  R --> A
  A --> B["Browser dashboard"]
```

- [Finora.pyw](Finora.pyw) starts the local server and opens the browser. The Python control window manages the server lifetime.
- [finora_local.py](finora_local.py) loads synthetic payments into memory. Persistent accounts and personal datasets use separate SQLite files. Once the demo snapshot exists, desktop runs without Docker or a running PostgreSQL server.
- [finora_studio.py](finora_studio.py) handles imports, cleaning, comparisons, seven-day projections and exports. Dataset Copilot answers supported questions with local calculations. Optional Groq drafts send text you review to an external service.
- [run_pipeline.py](run_pipeline.py) validates, transforms and loads the synthetic snapshot. The [setup guide](SETUP.md) covers the separate report-generation steps. A fresh clone needs these generated files for the complete desktop experience.

## Synthetic payments benchmark

| Measurement | Result |
|---|---:|
| Raw payment rows | 100,000 |
| Valid, distinct attempts | 99,000 |
| Successful / failed | 94,096 / 4,904 |
| Successful volume | ₹36,50,61,762.93 |
| Success rate | 95.05% |
| Paying customers | 5,000 |

The pipeline removes 500 duplicate rows and excludes 300 missing amounts and 200 negative amounts. Failed payments still count as attempts. Only successful payments contribute to volume and average payment size.

<details><summary>See the synthetic payments replay</summary>

![Payment replay](media/live1440.png)

</details>

## Model evaluation

**Fraud review.** Logistic regression beat histogram gradient boosting on validation average precision. On the last two months, 233 of 16,457 attempts were simulated positives. Reviewing the top 1% by score selected 165 attempts and found 11 positives. That is 6.67% precision, 4.72% recall and 4.71× the overall positive rate. The queue missed 222 positives. Feature contributions explain the model's log-odds score. This experiment supports manual review only.

**Customer segmentation.** K-means groups customers using recency, frequency and monetary value. S2 represented 2,893 customers and 76.47% of successful volume, compared with 2,107 customers and 23.53% for S1. These are exploratory clusters.

**Forecasting.** Four validation windows selected calendar ridge for a 31-day horizon. On two later windows its weighted absolute percentage error was 14.16%, compared with 13.57% for the historical mean. The simpler historical mean had lower test error. This 31-day experiment is separate from Studio’s seven-day forecast for uploaded files.

## Verification and limits

The [import](tests/test_import43.py), [Studio](tests/test_studio.py) and [campus](tests/test_campus.py) tests cover date inference, file formats, account isolation, exports and the investigation above. See [setup](SETUP.md) for test commands and the separate PostgreSQL integration suite.

This is a local portfolio project. Keep the server on localhost and use synthetic or non-sensitive data. Local databases lack application-level encryption. The risk model ranks synthetic examples for review and cannot establish fraud.

Built by [Shashwat Sahni](https://github.com/Shashwat162004).
