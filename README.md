# Network Incident Capstone — Start here

CMSC 495 · Group 5 · Prototype

**What you will do:** choose a firewall log file, add AI explanations, and upload the new file into Splunk.

```text
Original logs → Python + AI → Enriched file → Splunk → Human review
```

The original logs stay unchanged. Each new log keeps its original `message` and gains **`Ai Detection`** and **`Ai statement`**.

## Before You Get Started

If you are new to Splunk, two guides are available in the `doc` folder to help you get started:

- **Splunk_Quick_Installation_Guide** — Download and install Splunk Enterprise on your Mac or Windows device.
- **Splunk_HOW TO_Guide** — Set up your dashboard, upload logs, and view reports in Splunk.

### Project Workflow

The goal is to compare original security logs with AI-enriched logs using Splunk.

1. Install Splunk Enterprise.
2. Log in to your local Splunk instance.
3. Create the **CMSC 495** dashboard.
4. Upload the original JSON log file.
5. Run the project's AI workflow to generate an enriched log file.
6. Upload the AI-enriched JSON file into Splunk.
7. Review the updated dashboard and AI findings.


## 1. Get the project and Python

- Install **Python 3.12**: [Mac](https://www.python.org/downloads/macos/) · [Windows](https://www.python.org/downloads/windows/). On Linux, use your distribution's Python 3.12 package, including `venv` support. On Linux Mint/Ubuntu with Python 3.12 packages, that is `sudo apt install python3.12 python3.12-venv`.
- On GitHub, select **Code → Download ZIP**, then extract it. You need access to this private repository. If you already extracted it, use that folder.
- Keep the whole project folder together. Create the environment on each computer; do not copy a `.venv` from another computer.

## 2. Open a terminal in the project folder

The folder must contain **`start.py`** and **`requirements.txt`**.

- **Mac:** type `cd ` in Terminal, drag the extracted project folder into the window, and press Enter.
- **Windows:** open the extracted folder in File Explorer, right-click inside it, and choose **Open in Terminal**.
- **Linux:** open the extracted folder in your file manager, right-click inside it, and choose **Open in Terminal**.

## 3. Run ONE command

**Mac or Linux:**

```bash
python3.12 start.py
```

**Windows PowerShell:**

```powershell
py -3.12 start.py
```

The guided program creates `.venv`, installs the project's requirements, and asks you:

1. **Log file:** press Enter to try the included **one-event synthetic sample**, or paste the path to your own NDJSON file.
2. **Model ID:** enter a model available to your API project, such as `gpt-5.4-mini`. Press Enter instead to stop after validation.
3. **Run AI analysis?** type `y` to proceed. Each event sends one API request and consumes API usage.
4. **API key:** paste your project key at the hidden prompt and press Enter. Nothing appears while typing; the program does not save the key.

First-time setup needs internet and may take a few minutes. Later runs use the same command. There is no environment activation or separate server to start.

**Only want to check setup and the sample without AI?** Add `--check`:

```bash
python3.12 start.py --check
```

On Windows, use `py -3.12 start.py --check`. Expected: **`CHECK PASSED`**. This installs dependencies and validates the sample; it does not ask for a key, send logs to AI, or write an enriched file.

**No API key?** Use the saved result instead: [`examples/firewall_sample_Ai.ndjson`](examples/firewall_sample_Ai.ndjson). The team produced it on 2026-11-15 by running this program on the included sample with a real API key. It is the same file a live run creates, so you can open it to see the two AI fields and upload it to Splunk in step 4 without an API key, billing, or Python setup.

## 4. Upload the result into Splunk

After a successful AI run, the terminal prints **`UPLOAD THIS FILE TO SPLUNK`**, followed by the full file path. Every run gets a fresh folder under `var/post-scan/`.

1. Open **Splunk Web → Settings → Add Data → Upload**.
2. Select the printed **`*_Ai.ndjson`** file, or `examples/firewall_sample_Ai.ndjson` if you skipped the AI run.
3. Choose source type **`_json`**. Check that each log is a separate event and its timestamp and AI fields appear correctly.
4. Select an index you can write to and submit.
5. Open **Search & Reporting**, select **All time**, and search your index. This example assumes you chose `capstone_firewall` and processed the sample:

```spl
index=capstone_firewall source="*firewall_sample_Ai.ndjson"
| table timestamp event_id action message "Ai Detection" "Ai statement"
```

Change the index and filename for your own upload. The sample contains **1 event**, not the full 40-event dataset. Compare the imported count with the count printed by the program and review the AI explanation against the original message. Repeated uploads can create duplicates.

**Done:** you should see the original logs and the two added AI fields in Splunk. The program does not upload files to Splunk for you.

## If something goes wrong

| What you see | What to do |
| --- | --- |
| `python3.12` or `py` not found | Install Python 3.12, reopen the terminal, and try again. On Windows, include the Python launcher. |
| Cannot open `start.py` | Open a terminal in the extracted folder that contains that file. Older downloads need to be downloaded again after this change is merged. |
| Existing `.venv` cannot run | Rename only the `.venv` folder and rerun. Keep your project and `var` folder. |
| Dependency installation fails | Check the displayed installation error and internet connection, then rerun. On Mint/Ubuntu, confirm `python3.12-venv` is installed. |
| HTTP 401 | Check that you entered the complete, active API project key. |
| Model or usage error | Check that the model is available to your API project and its billing/limits allow requests. |
| Invalid input | Use UTF-8 NDJSON: one complete JSON object per line. Use original logs, without existing AI fields. |

Use an [OpenAI API project key](https://platform.openai.com/api-keys) with active API access/billing. A ChatGPT subscription alone does not establish that API usage is available. Use only logs you are allowed to send to OpenAI. Review AI assessments before relying on them.

## Optional reference

- [Manual enrichment commands and details](docs/log-enrichment.md)
- [Older CSV dashboard: purpose and startup](docs/dashboard.md) — a separate demo; the enriched-log CSV connection is not implemented yet.
- [Analyst review CSV export](docs/analyst-review-export.md) — optional download of saved network-flow analysis and review decisions from the Streamlit dashboard.
- [Developer tests and checks](docs/dashboard.md#development-and-verification)
- [Confirmed verification results](docs/verification.md)

| Team member | Project role |
| --- | --- |
| Edgar Lopez | Lead Architect, Splunk integration, shared interface design |
| Luis Dominguez | Integration Lead, API and model integration, shared interface design |
