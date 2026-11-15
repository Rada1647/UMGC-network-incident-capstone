"""Guided setup and firewall-log enrichment for macOS, Windows, and Linux."""

import argparse
import getpass
import os
from pathlib import Path
import subprocess
import sys
import uuid
import venv
from datetime import datetime


def environment_python(root: Path) -> Path:
    folder = "Scripts" if os.name == "nt" else "bin"
    executable = "python.exe" if os.name == "nt" else "python"
    return root / ".venv" / folder / executable


def prepare_environment(root: Path) -> Path:
    """Install the unchanged project requirements in a project-local environment."""
    python = environment_python(root)
    if not (root / ".venv").exists():
        print("Creating this computer's Python environment...", flush=True)
        venv.EnvBuilder(with_pip=True).create(root / ".venv")
    try:
        result = subprocess.run(
            [str(python), "-c", "import sys; sys.exit(sys.version_info[:2] != (3, 12))"],
            check=False, capture_output=True,
        )
    except OSError:
        result = None
    if result is None or result.returncode:
        raise RuntimeError(
            "The existing .venv cannot run Python 3.12 on this computer. "
            "Rename the .venv folder and run this command again. Keep your project and var folders."
        )
    pip = subprocess.run([str(python), "-m", "pip", "--version"], capture_output=True)
    if pip.returncode:
        subprocess.run([str(python), "-m", "ensurepip"], check=True)
    print("Checking/installing project dependencies (first run can take a few minutes)...", flush=True)
    subprocess.run([str(python), "-m", "pip", "install", "-r", str(root / "requirements.txt")],
                   cwd=root, check=True)
    return python


def run_guided(root: Path, source: str | None, check_only: bool) -> int:
    # These imports happen after setup; starting the script needs only Python.
    from capstone.log_enrichment import OpenAIResponsesAssessor, enrich_file, plan_enrichment

    print("\nFirewall logs -> AI explanations -> enriched file -> manual Splunk upload")
    if source is None:
        source = "" if check_only else input(
            "Log file path (press Enter to try the 1-event sample): "
        ).strip()
    if len(source) >= 2 and source[0] == source[-1] and source[0] in "\"'":
        source = source[1:-1]
    path = Path(source or "examples/firewall_sample.ndjson").expanduser()
    if not path.is_absolute():
        path = root / path
    output = root / "var" / "post-scan" / (
        "run-" + datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8]
    )
    plan = plan_enrichment(path, output)
    count = len(plan.records)
    print(f"\nValidated {count} log event(s).")
    print(f"Input: {plan.source}")
    print(f"Input SHA-256: {plan.source_sha256}")
    print(f"New output: {plan.destination}")
    if check_only:
        print("CHECK PASSED: no AI requests made; no enriched file written.")
        return 0
    model = input("Model ID from your API project (example: gpt-5.4-mini; Enter to stop): ").strip()
    if not model:
        print("Validation complete. No AI requests made; no enriched file written.")
        return 0
    print(f"AI analysis sends {count} complete event(s) to OpenAI, one request per event, using {model}.")
    print("This consumes API usage. The original file stays unchanged.")
    if input("Run AI analysis now? [y/N]: ").strip().lower() not in ("y", "yes"):
        print("Stopped. No AI requests made; no enriched file written.")
        return 0
    key = getpass.getpass("OpenAI project API key (hidden; not saved): ")
    assessor = OpenAIResponsesAssessor(key, model)
    destination = enrich_file(plan, assessor)
    print(f"\nPASS: enriched {count} event(s). Your original file is unchanged.")
    print(f"\nUPLOAD THIS FILE TO SPLUNK:\n{destination}")
    print("\nSplunk Web: Settings -> Add Data -> Upload -> select that file.")
    print("Choose the _json source type, check the preview, select your index, and submit.")
    print("Review the original message, Ai Detection, and Ai statement in Splunk.")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Set up and validate only; no AI requests or API key needed.")
    parser.add_argument("--input", help="NDJSON path; defaults to a sample in check mode, otherwise asks you.")
    parser.add_argument("--environment-ready", action="store_true", help=argparse.SUPPRESS)
    arguments = list(sys.argv[1:] if argv is None else argv)
    args = parser.parse_args(arguments)
    if sys.version_info[:2] != (3, 12):
        print("Use Python 3.12: macOS/Linux: python3.12 start.py | Windows: py -3.12 start.py", file=sys.stderr)
        return 1
    root = Path(__file__).resolve().parent
    try:
        if not args.environment_ready:
            python = prepare_environment(root)
            return subprocess.run(
                [str(python), str(root / "start.py"), "--environment-ready", *arguments], cwd=root,
            ).returncode
        from capstone.log_enrichment import EnrichmentError
        try:
            return run_guided(root, args.input, args.check)
        except EnrichmentError as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 1
    except subprocess.CalledProcessError:
        print("Setup stopped. Check the installation error above and your internet connection, then rerun.", file=sys.stderr)
        return 1
    except (OSError, RuntimeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("\nStopped. No automatic retry. Earlier requests may have consumed usage if analysis had started.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
