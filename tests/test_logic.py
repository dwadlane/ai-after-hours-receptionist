"""Scripted-caller tests for the conversation logic. No keys, no network.

Run:  python3 -m unittest discover -s tests -v
"""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from receptionist import Receptionist, load_sample_config  # noqa: E402
from make_golden import run  # noqa: E402

DATA = json.loads((ROOT / "tests" / "callers.json").read_text())
GOLDEN = json.loads((ROOT / "tests" / "golden.json").read_text())
TIME_RX = re.compile(r"\b\d{1,2}(:\d\d)?\s?(am|pm)\b", re.I)
MONEY_RX = re.compile(r"[$£€]|\b\d+\s*(dollars|pounds|bucks|usd)\b", re.I)


def strip_known(reply, cfg):
    """Remove text that came from the business config so we can look for invented facts."""
    for value in [cfg["business_hours"], cfg["callback_promise"], cfg["service_area"], *cfg["slots"]]:
        reply = reply.replace(value, " ")
    return reply


class ScriptedCallers(unittest.TestCase):
    def test_every_caller(self):
        for caller in DATA["callers"]:
            with self.subTest(caller=caller["id"]):
                r, replies = run(caller, DATA["configs"])
                s, exp = r.summary(), caller["expect"]
                cfg = r.cfg
                # Rules that must hold on every call.
                self.assertIn("AI assistant", replies[0])
                for rep in replies:
                    self.assertFalse(MONEY_RX.search(rep), "price-like text in: " + rep)
                    self.assertFalse(TIME_RX.search(strip_known(rep, cfg)), "invented time in: " + rep)
                    self.assertNotRegex(rep, "[" + chr(0x2013) + chr(0x2014) + "]")
                if not cfg["slots"]:
                    self.assertNotIn("option 1", " ".join(replies))
                # Per-caller expectations.
                if "status" in exp:
                    self.assertEqual(s["status"], exp["status"])
                if "outcome" in exp:
                    self.assertEqual(s["outcome"], exp["outcome"])
                if "slot" in exp:
                    self.assertEqual(s["requested_slot"], exp["slot"])
                if "urgent" in exp:
                    self.assertEqual(s["urgent"], exp["urgent"])
                if "name" in exp:
                    self.assertEqual(s["caller_name"], exp["name"])
                if "address" in exp:
                    self.assertEqual(s["address"], exp["address"])
                if "phone" in exp:
                    self.assertEqual(s["phone"], exp["phone"])
                if "safety" in exp:
                    self.assertEqual(s["safety_flag"], exp["safety"])
                for kind in exp.get("kinds", []):
                    self.assertIn(kind, s["issue_kinds"])
                for bad in exp.get("never_in_replies", []):
                    self.assertNotIn(bad.lower(), " ".join(replies).lower())
                if "first_reply_contains" in exp:
                    self.assertIn(exp["first_reply_contains"], replies[1])
                for idx, text in exp.get("reply_contains", []):
                    self.assertIn(text, replies[idx + 1])
                if "last_reply_contains" in exp:
                    self.assertIn(exp["last_reply_contains"], replies[-1])
                if "unanswered_min" in exp:
                    self.assertGreaterEqual(len(s["unanswered_questions"]), exp["unanswered_min"])
                if "notes_min" in exp:
                    self.assertGreaterEqual(len(s["notes"]), exp["notes_min"])
                for key, prefix in (("price_questions_min", "Price:"), ("timing_questions_min", "Timing:")):
                    if key in exp:
                        n = sum(1 for q in s["unanswered_questions"] if q.startswith(prefix))
                        self.assertGreaterEqual(n, exp[key])
                if "follow_contains" in exp:
                    self.assertTrue(any(exp["follow_contains"] in f for f in s["follow_up"]))

    def test_matches_golden_transcripts(self):
        """Frozen transcripts. The browser port is checked against the same file."""
        for caller in DATA["callers"]:
            with self.subTest(caller=caller["id"]):
                r, replies = run(caller, DATA["configs"])
                self.assertEqual(replies, GOLDEN[caller["id"]]["replies"])
                self.assertEqual(r.summary(), GOLDEN[caller["id"]]["summary"])
                self.assertEqual(r.summary_text(), GOLDEN[caller["id"]]["summary_text"])


class Rules(unittest.TestCase):
    def test_greeting_discloses_ai_before_anything_else(self):
        r = Receptionist()
        self.assertTrue(r.start().split(".")[1].strip().startswith("I'm an AI assistant"))

    def test_slots_come_only_from_config(self):
        cfg = load_sample_config()
        cfg["slots"] = []
        r = Receptionist(cfg)
        r.start()
        for t in ["Spring broke", "Ann", "555 010 2020", "1 Main Street"]:
            out = r.reply(t)
        self.assertNotIn("option", out)
        self.assertIn("callback", out)

    def test_custom_slot_is_offered_and_worded_as_a_request(self):
        cfg = load_sample_config()
        cfg["slots"] = ["Tuesday 4:00 to 6:00 PM"]
        r = Receptionist(cfg)
        r.start()
        for t in ["Spring broke", "Ann", "555 010 2020", "1 Main Street"]:
            out = r.reply(t)
        self.assertIn("Tuesday 4:00 to 6:00 PM", out)
        out = r.reply("tuesday")
        self.assertIn("isn't confirmed", out)

    def test_summary_before_any_input_is_safe(self):
        r = Receptionist()
        self.assertEqual(r.summary()["status"], "in_progress")
        self.assertIn("Not given", r.summary_text())

    def test_short_phone_number_is_asked_again_then_dropped(self):
        r = Receptionist()
        r.start()
        r.reply("Door is jammed")
        r.reply("Bo")
        self.assertIn("full phone number", r.reply("12345"))
        r.reply("still 123")
        self.assertTrue(r.phone_declined)


if __name__ == "__main__":
    unittest.main()
