import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from capstone.log_enrichment import AI_FIELDS, EnrichmentError
from start import run_guided


class GuidedStartTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(prefix="capstone setup ")))
        self.source = self.root / "examples" / "firewall_sample.ndjson"
        self.source.parent.mkdir()
        self.event = {"message": "Denied application 正常", "action": "deny", "event_id": "FW-0040"}
        self.raw = (json.dumps(self.event, ensure_ascii=False) + "\n").encode("utf-8")
        self.source.write_bytes(self.raw)

    def test_check_needs_no_input_key_or_api_and_creates_no_output(self):
        with patch("builtins.input") as prompt, patch("start.getpass.getpass") as key, \
                patch("capstone.log_enrichment.urlopen") as transport, redirect_stdout(io.StringIO()) as output:
            self.assertEqual(run_guided(self.root, None, True), 0)
        prompt.assert_not_called()
        key.assert_not_called()
        transport.assert_not_called()
        self.assertIn("CHECK PASSED", output.getvalue())
        self.assertFalse((self.root / "var").exists())

    def test_invalid_later_event_stops_before_model_key_or_api(self):
        self.source.write_bytes(self.raw + b"not-json\n")
        with patch("builtins.input") as prompt, patch("start.getpass.getpass") as key, \
                patch("capstone.log_enrichment.urlopen") as transport:
            with self.assertRaises(EnrichmentError), redirect_stdout(io.StringIO()):
                run_guided(self.root, str(self.source), False)
        prompt.assert_not_called()
        key.assert_not_called()
        transport.assert_not_called()
        self.assertFalse((self.root / "var").exists())

    def test_declining_paid_run_never_prompts_for_key_or_calls_api(self):
        with patch("builtins.input", side_effect=["", "test-model", "n"]), \
                patch("start.getpass.getpass") as key, patch("capstone.log_enrichment.urlopen") as transport, \
                redirect_stdout(io.StringIO()):
            self.assertEqual(run_guided(self.root, None, False), 0)
        key.assert_not_called()
        transport.assert_not_called()
        self.assertFalse((self.root / "var").exists())

    def test_confirmed_runs_preserve_source_and_use_separate_outputs(self):
        assessment = {"Ai Detection": "Denied application", "Ai statement": "Review this denied policy event."}
        payload = {"status": "completed", "output": [{"type": "message", "content": [
            {"type": "output_text", "text": json.dumps(assessment)},
        ]}]}
        for _ in range(2):
            with patch("builtins.input", side_effect=["test-model", "yes"]), \
                    patch("start.getpass.getpass", return_value="mock-secret-key"), \
                    patch("capstone.log_enrichment.urlopen", return_value=io.BytesIO(json.dumps(payload).encode())) as transport, \
                    redirect_stdout(io.StringIO()) as output:
                self.assertEqual(run_guided(self.root, f'"{self.source}"', False), 0)
            transport.assert_called_once()
            self.assertIn("UPLOAD THIS FILE TO SPLUNK", output.getvalue())
            self.assertNotIn("mock-secret-key", output.getvalue())
        outputs = list((self.root / "var" / "post-scan").glob("run-*/*_Ai.ndjson"))
        self.assertEqual(len(outputs), 2)
        for result in outputs:
            event = json.loads(result.read_text(encoding="utf-8"))
            self.assertEqual({k: v for k, v in event.items() if k not in AI_FIELDS}, self.event)
            self.assertEqual({k: event[k] for k in AI_FIELDS}, assessment)
            self.assertFalse(list(result.parent.glob(".enrich-*")))
        self.assertEqual(self.source.read_bytes(), self.raw)
