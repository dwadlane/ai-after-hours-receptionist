"""Regression cases for the audit findings. The same file drives tests/js/regressions.test.mjs,
so the Python and browser versions are held to identical expectations."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from receptionist import Receptionist, load_sample_config  # noqa: E402

CASES = json.loads((ROOT / "tests" / "regressions.json").read_text(encoding="utf-8"))
CONFIGS = json.loads((ROOT / "tests" / "callers.json").read_text(encoding="utf-8"))["configs"]


def expand(turns, intake):
    out = []
    for t in turns:
        out.extend(intake if t == "$INTAKE" else [t])
    return out


def make(config_name):
    cfg = CONFIGS.get(config_name or "sample")
    return Receptionist(load_sample_config() if cfg == "SAMPLE" else cfg)


def check(tc, r, replies, exp):
    s = r.summary()
    for key in ("caller_name", "phone", "address", "requested_slot", "outcome", "safety_flag",
                "urgent", "status", "issue"):
        if key in exp:
            tc.assertEqual(s[key], exp[key], key)
    if "notes_len" in exp:
        tc.assertEqual(len(s["notes"]), exp["notes_len"])
    if "unanswered_len" in exp:
        tc.assertEqual(len(s["unanswered_questions"]), exp["unanswered_len"])
    if "kinds_include" in exp:
        tc.assertIn(exp["kinds_include"], s["issue_kinds"])
    for idx, text in exp.get("reply_contains", []):
        tc.assertIn(text, replies[idx])
    if "last_reply_contains" in exp:
        tc.assertIn(exp["last_reply_contains"], replies[-1])


class Regressions(unittest.TestCase):
    def test_cases(self):
        for c in CASES["cases"]:
            with self.subTest(case=c["id"]):
                r = make(c.get("config"))
                replies = [r.start()] + [r.reply(t) for t in expand(c["turns"], CASES["intake"])]
                if c.get("hangup"):
                    r.hangup()
                check(self, r, replies, c["expect"])

    def test_emergencies_are_flagged(self):
        for text in CASES["safety_yes"]:
            with self.subTest(text=text):
                r = make(None)
                r.start()
                self.assertIn("emergency number", r.reply(text))
                self.assertTrue(r.summary()["safety_flag"])

    def test_harmless_text_is_not_flagged(self):
        for text in CASES["safety_no"]:
            with self.subTest(text=text):
                r = make(None)
                r.start()
                r.reply(text)
                self.assertFalse(r.summary()["safety_flag"])

    def test_emergency_mid_call(self):
        f = CASES["safety_follow_up"]
        r = make(None)
        replies = [r.start()] + [r.reply(t) for t in f["turns"]]
        check(self, r, replies, f["expect"])


if __name__ == "__main__":
    unittest.main()
