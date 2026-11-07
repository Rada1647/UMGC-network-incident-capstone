# AI-Assisted Network Incident Management System

CMSC 495 · Group 5 · Starter prototype

The local dashboard helps a security analyst decide which network flows to investigate first. It accepts a nine-column Splunk-format CSV, sends validated JSON to FastAPI, scores the flows with an offline-trained Isolation Forest, and stores the analysis and review decisions in SQLite.

The project also includes a **pre-Splunk AI log enrichment command** matching the firewall-log example: read an NDJSON file, ask an OpenAI model to assess each event, preserve its original `message` and other fields, and add `Ai Detection` and `Ai statement`. It writes a new `*_Ai.ndjson` file in a chosen output folder. See [AI log enrichment](docs/log-enrichment.md) for account setup, commands for every OS, and Splunk import steps.

| Team member | Project role |
| --- | --- |
| Edgar Lopez | Lead Architect, Splunk integration, shared interface design |
| Luis Dominguez | Integration Lead, API and model integration, shared interface design |

Record implementation contributions as the team reviews and commits work. The starter includes generated synthetic data for the integration demo. The team still needs to verify the CICIDS2017 normalization and Splunk round trip and evaluate detection on held-out laboratory flows.

## Quick start

- **Add AI explanations to firewall logs before Splunk:** follow [AI log enrichment](docs/log-enrichment.md). Start with its free dry run; live analysis uses an API project key and API credits/billing.
- **Try the app:** follow [Set up and run](#set-up-and-run), then [Review a flow](#review-a-flow). The generated sample lets you try the app without Splunk or a downloaded dataset.
- **Work with a dataset in Splunk:** follow [Import and export a CSV with Splunk](#import-and-export-a-csv-with-splunk). This browser workflow is the same on macOS, Windows, and Linux.
- **Contribute code:** run the checks under [Development and verification](#development-and-verification) before opening a pull request.

## Set up and run

Install **Python 3.12** and **Git** first. For this private repository, accept your GitHub collaborator invitation before cloning. In macOS/Linux **Terminal**, or Windows **PowerShell**, download the project once:

```text
git clone https://github.com/Rada1647/UMGC-network-incident-capstone.git
cd UMGC-network-incident-capstone
```

If you already have the project, open its folder instead of cloning it again. Run all commands below from that folder. Create a separate virtual environment on each computer; generate the local demo/model there as well.

### macOS Terminal or Linux Terminal

```bash
python3.12 --version
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m capstone.demo
```

The version command must report **3.12.x**. If `python3.12` is missing, install Python 3.12 before continuing; do not replace the operating system's Python. On Mint 22, if the installed Python 3.12 lacks `venv`, install its support with `sudo apt install python3.12-venv`. See [Python on macOS](https://docs.python.org/3.12/using/mac.html) for Mac installation guidance.

### Windows PowerShell

```powershell
py -3.12 --version
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m capstone.demo
```

The version command must report **3.12.x**. If `py` or Python 3.12 is missing, install Python 3.12 with its launcher, reopen PowerShell, and try again. See [Python on Windows](https://docs.python.org/3.12/using/windows.html).

These instructions call the environment's Python directly, so you do not need to activate it or change PowerShell execution policy. See the [Python virtual environment guide](https://docs.python.org/3.12/library/venv.html).

### Start both services

Keep two terminals open in the project folder. In **terminal 1**, start FastAPI with the command for your operating system and leave it running.

macOS/Linux:

```bash
.venv/bin/python -m uvicorn capstone.api:app --host 127.0.0.1 --port 8000 --workers 1
```

Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m uvicorn capstone.api:app --host 127.0.0.1 --port 8000 --workers 1
```

In **terminal 2**, start the dashboard and leave it running.

macOS/Linux:

```bash
.venv/bin/python -m streamlit run dashboard.py
```

Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m streamlit run dashboard.py
```

Open `http://127.0.0.1:8501` in a browser. Both processes use loopback on the same computer. Run them as your regular user. Stop either service with **Ctrl+C** in its terminal, including on a Mac.

FastAPI defaults to `var/` for its database, model, and asset map. `CAPSTONE_DATA_DIR` selects a different local directory; use the same directory when generating the demo and starting/restarting FastAPI. If you change the API port, set `CAPSTONE_API_PORT` in the dashboard terminal to match. Environment variable syntax differs by shell:

| Setting | macOS/Linux Terminal (bash/zsh) | Windows PowerShell |
| --- | --- | --- |
| Data directory example | `export CAPSTONE_DATA_DIR="var"` | `$env:CAPSTONE_DATA_DIR = "var"` |
| API port example | `export CAPSTONE_API_PORT="8000"` | `$env:CAPSTONE_API_PORT = "8000"` |

## Review a flow

1. Upload `var/synthetic_splunk_format.csv` and select **Analyze CSV**. The generated CSV has 30 synthetic flows. The demo includes high priorities for repeated flagged activity and a synthetic critical asset.
2. Copy the analysis ID. Select a flow under **Inspect a flow** to see its reasons and original values. Set **Review status** to `reviewed` or `dismissed` and select **Save review**.
3. Stop and restart FastAPI with the same command and data directory. Paste the saved ID into **Saved analysis ID** and select **Reopen analysis**. The original data, model result, and updated review status should appear.

Anomaly scores express relative unusualness. Review priorities combine flagged flows with repeated activity in the uploaded batch and synthetic asset importance. Each new analysis starts with `unreviewed` results. If a connection drops during a save, the dashboard reports an unknown outcome. Each new analyze submission creates a new analysis ID.

## Import and export a CSV with Splunk

Use Splunk Web in a browser on macOS, Windows, or Linux. This task does not require the Python app. You need a Splunk Web address and an account allowed to upload data. If you do not have them, ask your Splunk administrator. A native Splunk installation is optional; check the [system requirements](https://help.splunk.com/en/splunk-enterprise/administer/install-and-upgrade/10.6/plan-your-splunk-enterprise-installation/system-requirements-for-use-of-splunk-enterprise-on-premises) for your version and hardware before installing it.

1. Pick one CICIDS2017 CSV file containing timestamps and source/destination information. Keep the original file unchanged and note its download source and filename.
2. In Splunk Web, open **Settings > Add Data > Upload** and select the CSV.
3. Check the preview: the source type should be CSV, columns should be separate fields, and timestamps should match the file. Confirm the dataset's time zone rather than assuming your computer's local time zone.
4. Select an index you are allowed to use. Write down its name, then review and submit the upload. If uploading is unavailable, ask the Splunk administrator for help.
5. Open **Search & Reporting**, set the time picker to **All time** because CICIDS2017 contains historical events, and run this query. Replace `YOUR_INDEX_NAME` with your actual index; select only the uploaded source file if that index contains other data.

   ```spl
   index=YOUR_INDEX_NAME
   | head 30
   ```

6. Export the results as **CSV** using the search's **Export** control.
7. Record the exported CSV, a screenshot of the search/results, the dataset filename, the search query, the index name, and the time zone used in your local verification notes. Share sanitized samples through your project's agreed channel. Keep raw source files, IP addresses, labels, and credentials out of GitHub demo files.

This first export checks that data can go into Splunk and come back out. Raw dataset columns are **not yet the dashboard's required format**. Normalize the data and validate the final nine-column export using [Splunk exchange](#splunk-exchange) before uploading it to the app. Keep attack labels separate from the scoring input.

References: [Splunk CSV field extraction](https://help.splunk.com/en/data-management/onboard-data-to-splunk-enterprise/get-data-in/10.6/configure-indexed-field-extraction/extract-fields-from-files-with-structured-data) and [exporting search results](https://help.splunk.com/en/splunk-enterprise/search/search-manual/10.0/export-search-results/export-data-using-splunk-web). Button labels can vary by Splunk version.

## Splunk exchange

1. Choose CICIDS2017 flow files containing timestamps and source and destination metadata. Confirm the time zone, headers, and measurement units with the selected files. Normalize up to 10,000 rows offline, use pseudonymous host and asset IDs, and save labels separately by event ID. Generate the event ID by hashing the source file SHA-256 digest, a colon, and the one-based data row number with SHA-256.
2. Index a small, label-free normalized sample in `capstone_flows`. Use consistent UTC timestamp precision in the exported `event_time` field. In Splunk Search, select a time range that includes the imported sample and run the query below.

   ```spl
   index=capstone_flows
   | sort 0 event_time event_id
   | head 1000
   | table event_id event_time source_id asset_id duration_us fwd_packets bwd_packets fwd_bytes bwd_bytes
   ```

3. Export the search results as CSV. Compare row counts, event IDs, and all field values against the corresponding normalized input rows before using the export as the real demo fixture. Keep raw data, labels, IP addresses, and credentials out of shared demo files. [Splunk Web export guide](https://help.splunk.com/en/splunk-enterprise/search/search-manual/10.0/export-search-results/export-data-using-splunk-web)

The dashboard checks the header order and accepts 1–1,000 data rows and up to 2 MiB. It reports identical records removed and rejects conflicting duplicates and invalid rows. The API separately enforces strict JSON types, unique IDs, a 2 MiB body limit, and one active analysis. Validate real data preparation and the Splunk query against your selected dataset and installation.

## API and data storage

Open `http://127.0.0.1:8000/docs` for the interactive API reference.

| Method and path | Purpose |
| --- | --- |
| `GET /v1/health` | Check model, asset map, and database readiness |
| `POST /v1/analyze` | Send `{"schema_version":"1.0","records":[...]}` and receive a saved analysis ID and results |
| `GET /v1/analyses/{analysis_id}` | Reopen a stored run with original inputs, scores, and current review states |
| `PATCH /v1/analyses/{analysis_id}/events/{event_id}/review` | Update review state with `{"review_status":"reviewed"}` |

Send `Content-Type: application/json` on POST and PATCH. `analysis_id` is a lowercase UUID v4. `event_id` is 64 lowercase hexadecimal characters. `event_time` is UTC and ends in `Z`. Flow duration is in microseconds. Event counts and byte totals are nonnegative integers. Errors return `error.code`, `error.message`, `error.request_id`, and `error.details`. A second active analysis receives `429` and `Retry-After: 2`.

FastAPI owns all database access. A transaction saves one run and its results together. Review updates only change state and timestamp. Each model bundle records its feature order, transform, threshold, seed, split digest, package versions, and model hash. Generate or install a team-built bundle locally and restart FastAPI to load it. When a model cannot load, saved analyses remain readable if SQLite is available.

## Development and verification

macOS/Linux, from the project folder:

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m coverage run --source=capstone,dashboard -m unittest discover -s tests -v
.venv/bin/python -m coverage report -m
.venv/bin/python -m scripts.smoke_test
.venv/bin/python -m scripts.benchmark
```

Windows PowerShell, from the project folder:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m coverage run --source=capstone,dashboard -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m coverage report -m
.\.venv\Scripts\python.exe -m scripts.smoke_test
.\.venv\Scripts\python.exe -m scripts.benchmark
```

The smoke test starts both services on loopback, submits the synthetic CSV through the same API client used by the dashboard, saves a review, and restarts the API to verify persistence. Follow the browser steps above to verify the dashboard interaction. With your regular API running, add `--http` to the benchmark command for your operating system to also time the client request through SQLite; it saves six synthetic analyses to that API's database.

Confirmed local and GitHub Actions verification currently covers Linux/Ubuntu. The macOS and Windows commands follow Python's platform conventions but have not yet been executed on those systems. Keep the dependency pins unchanged and include your OS, Python version, command, and full error when reporting a setup issue.

The GitHub workflow runs tests, records coverage, and launches a clean source snapshot on Ubuntu. Successful runs and a downloaded evidence artifact are recorded in [verification and handoff](docs/verification.md). Retain the final run link, screenshots, and artifact for the presentation. Capture the real-data demo and review a teammate’s pull request before describing those results in the presentation or position paper.
