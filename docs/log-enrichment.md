# Manual AI log-enrichment reference

**New users: follow the [simple guided setup in the README](../README.md).** This page is optional reference for running commands directly.

This command implements the workflow shown in the team's firewall-log example:

```text
Original NDJSON logs → Python + OpenAI API → New enriched NDJSON → Splunk
```

Python reads each event, sends it to an OpenAI model, and adds exactly two fields: **`Ai Detection`** and **`Ai statement`**. The original `message`, timestamp, and all other field values stay in the new event. The original file stays untouched. The command saves the completed new file in your chosen folder; it does not delete or move the original.

This is a separate route from the existing Isolation Forest dashboard. Firewall NDJSON is not the dashboard's nine-column flow CSV. The enrichment command does not require FastAPI, Streamlit, Splunk, or the Isolation Forest model to be running. Splunk ingestion is a separate manual step below.

## 1. Set up the project once

Follow the [README](../README.md) to open the extracted project folder and run `python3.12 start.py --check` (Mac/Linux) or `py -3.12 start.py --check` (Windows). This creates `.venv`, installs `requirements.txt`, and checks the sample. Then you can use the direct commands below from that same folder. No demo generation or servers are needed.

The included `examples/firewall_sample.ndjson` contains **one synthetic event** transcribed from the example image. It is not the team's full 40-event file. NDJSON means one complete JSON object on each line, with no surrounding array. A JSON object spread over several lines, as displayed in the image, must be saved as a single line in the file.

## 2. Try a dry run first (no account or API charge)

macOS or Linux Terminal:

```bash
.venv/bin/python -m scripts.enrich_logs --input examples/firewall_sample.ndjson --output-dir var/post-scan --dry-run
```

Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m scripts.enrich_logs --input examples/firewall_sample.ndjson --output-dir var/post-scan --dry-run
```

Expected: `Validated 1 log events`, the source SHA-256, the proposed output path, and `DRY RUN`. This validates the complete input without sending logs, calling OpenAI, or writing an enriched file. A passing dry run does not test API access or AI accuracy.

## 3. Configure your API project

The chosen connection uses an **OpenAI API project key**, not your ChatGPT password or a browser session. Eligible Pro accounts can claim an API-credit benefit by linking the appropriate API organization. Check **ChatGPT Settings → Billing** for the API-credits benefit, or the API Platform's Billing page, and confirm eligibility and available balance. A Pro subscription alone does not confirm that this project's API access or credits are active. See the [official ChatGPT API credits guide](https://developers.openai.com/api/docs/guides/chatgpt-api-credits).

Create a project API key in [API Platform](https://platform.openai.com/api-keys). Use a model available to that project that supports [Structured Outputs with the Responses API](https://developers.openai.com/api/docs/guides/structured-outputs). Copy its exact model ID for the next command. There is no default model, so the program cannot silently select a paid model for you.

Use `--prompt-key` to enter the key privately in your own terminal. The key is hidden and is not saved by this program. Do not paste it into chat, source code, screenshots, GitHub, or a shared document. Alternatively, your local secret manager can provide `OPENAI_API_KEY`; `OPENAI_MODEL` can supply the model ID. This command does not load `.env` files automatically. Follow [OpenAI's key guidance](https://developers.openai.com/api/docs/guides/production-best-practices).

Live processing sends the **entire event**, including its message and addresses, to OpenAI. Use the synthetic sample first and only submit logs you are allowed to send. Each event makes one API request and consumes API usage. Forty events means forty requests. The request uses `store: false`; this is not a claim of zero data retention. Check your account's data controls and credit/billing limits before using real logs.

## 4. Run actual AI analysis

Replace `YOUR_MODEL_ID` with the model ID from your API project. These commands process the one-event sample first.

macOS or Linux Terminal:

```bash
.venv/bin/python -m scripts.enrich_logs --input examples/firewall_sample.ndjson --output-dir var/post-scan --model YOUR_MODEL_ID --prompt-key
```

Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m scripts.enrich_logs --input examples/firewall_sample.ndjson --output-dir var/post-scan --model YOUR_MODEL_ID --prompt-key
```

Enter your key at the hidden prompt. Success prints `PASS` and creates `var/post-scan/firewall_sample_Ai.ndjson`. Open that file and check the result. The following is an **illustrative excerpt written for this guide, not output from a live model run**:

```json
{
  "message": "File synchronization application not on approved software list.",
  "Ai Detection": "Unapproved application; connection denied",
  "Ai statement": "The firewall denied an unapproved application. Review the policy event; this record alone does not establish a successful transfer."
}
```

The actual saved event includes all original fields and appears on one line. Wording varies with the model. The program checks the two fields' format and length, not whether the model's interpretation is correct. Review its explanation against the log, especially `action`, before presenting the result as evidence. Each assessment sees one event; it has no cross-event history or external threat intelligence and takes no blocking action.

## 5. Use your own log file and folders

Replace the sample input with your actual file path and choose a new output folder. Quote paths containing spaces. For example, after replacing the paths and model ID:

macOS/Linux:

```bash
.venv/bin/python -m scripts.enrich_logs --input "/path/to/Pre-scan Splunk/firewall_logs_40.ndjson" --output-dir "/path/to/Post-scan Splunk" --dry-run
.venv/bin/python -m scripts.enrich_logs --input "/path/to/Pre-scan Splunk/firewall_logs_40.ndjson" --output-dir "/path/to/Post-scan Splunk" --model YOUR_MODEL_ID --prompt-key
```

Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m scripts.enrich_logs --input "C:\path\Pre-scan Splunk\firewall_logs_40.ndjson" --output-dir "C:\path\Post-scan Splunk" --dry-run
.\.venv\Scripts\python.exe -m scripts.enrich_logs --input "C:\path\Pre-scan Splunk\firewall_logs_40.ndjson" --output-dir "C:\path\Post-scan Splunk" --model YOUR_MODEL_ID --prompt-key
```

The new file is named `firewall_logs_40_Ai.ndjson`. Verify the dry run reports the actual number of input events; the filename does not determine the count. Files are limited to 2 MiB, 1,000 events, and 32 KiB per event. Blank lines are ignored. Existing AI fields, duplicate JSON keys, invalid JSON, or nonfinite numbers are rejected before API requests.

Existing output is never overwritten. Choose another output folder for another run. Before any model requests, a live run creates the output folder as needed, writes and syncs a temporary file, and checks hard-link support. A failed preparation stops the run without consuming API requests, and temporary files are cleaned up. A dry run checks the input and obvious output-path conflicts without creating folders or probing write access.

The complete file is published only after every assessment succeeds. An API refusal, incomplete response, access error, timeout, or invalid assessment stops the run without publishing a partial enriched file. Earlier requests may already have consumed credits. There are no automatic retries or resume support, so rerunning repeats those requests. Permissions, disk space, or other filesystem conditions can still change after preparation and prevent saving; use a local filesystem supporting hard links (such as APFS, NTFS, or ext4).

## 6. Import the enriched file into Splunk

These browser steps apply on macOS, Windows, and Linux. You need permission to upload data to your Splunk instance.

1. Open Splunk Web, then **Settings → Add Data → Upload**. Select the new `*_Ai.ndjson` file.
2. Select a JSON source type, such as **Structured → `_json`**, and inspect the preview. Confirm each line is a separate event, JSON fields are extracted, and event times match the original `timestamp` including its offset. Do not submit if the preview is incorrect.
3. Select an index you are allowed to use, such as `capstone_firewall`, then review and submit. Record the actual index and source filename. See [Splunk's structured-data extraction guide](https://help.splunk.com/en/data-management/onboard-data-to-splunk-enterprise/get-data-in/10.6/configure-indexed-field-extraction/extract-fields-from-files-with-structured-data).
4. In **Search & Reporting**, select **All time** and run the query below, replacing the index and filename with yours. The quoted field names preserve the spaces in the requested AI keys.

```spl
index=capstone_firewall source="*firewall_logs_40_Ai.ndjson"
| table timestamp event_id action message "Ai Detection" "Ai statement"
```

5. Check the imported count separately:

```spl
index=capstone_firewall source="*firewall_logs_40_Ai.ndjson"
| stats count
```

Compare it with the dry-run count. Repeated uploads can create duplicate events, so check the specific import/source before concluding the counts match. Inspect the AI fields and original messages. Save the query, counts, screenshots, model ID, source hash, and your review findings as evidence. Do not commit raw logs or credentials; `var/` and local `evidence/` are ignored.

The NDJSON import, model accuracy, and the team's full 40-event file still need a live check. The automated tests use mocked API responses to verify preservation and failure handling without spending credits.
