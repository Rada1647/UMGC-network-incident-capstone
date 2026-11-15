import json
import unittest
from pathlib import Path

from capstone.log_enrichment import AI_FIELDS, Assessment

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def read_events(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


class SavedExampleOutputTests(unittest.TestCase):
    """The committed AI result lets reviewers follow the workflow without an API key."""

    def test_saved_result_matches_the_sample_and_adds_valid_ai_fields(self):
        originals = read_events(EXAMPLES / "firewall_sample.ndjson")
        enriched = read_events(EXAMPLES / "firewall_sample_Ai.ndjson")
        self.assertEqual(len(enriched), len(originals))
        for original, event in zip(originals, enriched):
            self.assertEqual({key: event[key] for key in original}, original)
            self.assertEqual(set(event) - set(original), set(AI_FIELDS))
            Assessment.model_validate({field: event[field] for field in AI_FIELDS})


if __name__ == "__main__":
    unittest.main()
