"""Add AI assessment fields to an NDJSON log file before Splunk ingestion."""

import argparse
import getpass
import os
from pathlib import Path

from capstone.log_enrichment import EnrichmentError, OpenAIResponsesAssessor, enrich_file, plan_enrichment


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="Original NDJSON file (one JSON object per line).")
    parser.add_argument("--output-dir", required=True, type=Path, help="Folder for the new *_Ai.ndjson file.")
    parser.add_argument("--model", default=os.environ.get("OPENAI_MODEL"), help="Structured-output model ID from your API project.")
    parser.add_argument("--prompt-key", action="store_true", help="Read an API key privately without saving it.")
    parser.add_argument("--timeout", type=float, default=60, help="Seconds per OpenAI request (default: 60).")
    parser.add_argument("--max-events", type=int, default=1000, help="Maximum permitted events (1–1000).")
    parser.add_argument("--dry-run", action="store_true", help="Validate and show the plan; no model calls or output file.")
    args = parser.parse_args(argv)
    try:
        plan = plan_enrichment(args.input, args.output_dir, args.max_events)
        print(f"Validated {len(plan.records)} log events.")
        print(f"Input SHA-256: {plan.source_sha256}")
        print(f"Output: {plan.destination}")
        if args.dry_run:
            print("DRY RUN: no API requests made; no enriched file written.")
            return
        if not args.model:
            raise EnrichmentError("Supply --model or set OPENAI_MODEL to a model ID available in your API project.")
        key = os.environ.get("OPENAI_API_KEY", "")
        if args.prompt_key:
            key = getpass.getpass("OpenAI project API key (hidden): ")
        assessor = OpenAIResponsesAssessor(key, args.model, args.timeout)
        print(f"Analyzing with {assessor.model}: one API request per event.")
        destination = enrich_file(plan, assessor)
        print(f"PASS: enriched {len(plan.records)} events into {destination}. Original input preserved.")
    except (EnrichmentError, OSError) as error:
        parser.exit(1, f"ERROR: {error}\n")


if __name__ == "__main__":
    main()
