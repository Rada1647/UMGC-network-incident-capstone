# AI-Assisted Network Incident Management System

CMSC 495 · Group 5 · Starter prototype

The local dashboard helps a security analyst decide which network flows to investigate first. It accepts a nine-column Splunk-format CSV, sends validated JSON to FastAPI, scores the flows with an offline-trained Isolation Forest, and stores the analysis and review decisions in SQLite.

| Team member | Project role |
| --- | --- |
| Edgar Lopez | Lead Architect, Splunk integration, shared interface design |
| Luis Dominguez | Integration Lead, API and model integration, shared interface design |

Record implementation contributions as the team reviews and commits work. The starter includes generated synthetic data for the integration demo. The team still needs to verify the CICIDS2017 normalization and Splunk round trip and evaluate detection on held-out laboratory flows.

## Run on Linux Mint

Use Python 3.12. From the project directory, create a virtual environment, install dependencies, and prepare a demo bundle.

```bash
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m capstone.demo
```

If `venv` is unavailable on Mint 22, install it with `sudo apt install python3-venv`. If the system `python3` has a different version, use an installed `python3.12` interpreter for the venv.

In the first terminal, start the API with one worker.

```bash
source .venv/bin/activate
python -m uvicorn capstone.api:app --host 127.0.0.1 --port 8000 --workers 1
```

In a second terminal from the project directory, start the dashboard.

```bash
source .venv/bin/activate
python -m streamlit run dashboard.py
```

Open `http://127.0.0.1:8501`. Both processes use loopback. Run them as the local analyst. FastAPI defaults to `var/` for its database, model, and asset map. `CAPSTONE_DATA_DIR` selects a different local directory. If you change the API port, set `CAPSTONE_API_PORT` in the dashboard terminal to match.

## Review a flow

1. Upload `var/synthetic_splunk_format.csv` and select **Analyze CSV**. The generated CSV has 30 synthetic flows. The demo includes high priorities for repeated flagged activity and a synthetic critical asset.
2. Copy the analysis ID. Select a flow under **Inspect a flow** to see its reasons and original values. Set **Review status** to `reviewed` or `dismissed` and select **Save review**.
3. Stop and restart FastAPI with the same command and data directory. Paste the saved ID into **Saved analysis ID** and select **Reopen analysis**. The original data, model result, and updated review status should appear.

Anomaly scores express relative unusualness. Review priorities combine flagged flows with repeated activity in the uploaded batch and synthetic asset importance. Each new analysis starts with `unreviewed` results. If a connection drops during a save, the dashboard reports an unknown outcome. Each new analyze submission creates a new analysis ID.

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

The dashboard checks the header order and accepts 1–1,000 data rows and up to 2 MiB. It reports identical records removed and rejects conflicting duplicates and invalid rows. The API separately enforces strict JSON types, unique IDs, a 2 MiB body limit, and one active analysis. Real data preparation and the Splunk query must be validated against Edgar’s selected dataset and installation.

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

## Tests and portfolio evidence

```bash
python -m pip install -r requirements-dev.txt
coverage run --source=capstone,dashboard -m unittest discover -s tests -v
coverage report -m
python -m scripts.smoke_test
python -m scripts.benchmark
```

The smoke test starts both services on loopback, submits the synthetic CSV through the same API client used by the dashboard, saves a review, and restarts the API to verify persistence. Follow the browser steps above to verify the dashboard interaction. With your regular API running, `python -m scripts.benchmark --http` also times the client request through SQLite and saves six synthetic analyses to that API's database.

The GitHub workflow runs tests, records coverage, and launches a clean source snapshot on the runner. Once the team pushes to GitHub, save the run link and screenshots of the successful test and smoke steps, and retain the downloaded evidence artifact. Capture the real-data demo and review a teammate’s pull request before describing those results in the presentation or position paper. See [verification and handoff](docs/verification.md) for measured starter results and the evidence still needed.
