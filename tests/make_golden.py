"""Regenerate tests/golden.json from the Python logic. Review the diff before committing."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from receptionist import Receptionist, load_sample_config  # noqa: E402


def run(caller, configs):
    cfg = configs[caller["config"]]
    cfg = load_sample_config() if cfg == "SAMPLE" else cfg
    r = Receptionist(cfg)
    replies = [r.start()] + [r.reply(t) for t in caller["turns"]]
    return r, replies


if __name__ == "__main__":
    data = json.loads((ROOT / "tests" / "callers.json").read_text())
    out = {}
    for c in data["callers"]:
        r, replies = run(c, data["configs"])
        out[c["id"]] = {"replies": replies, "summary": r.summary(), "summary_text": r.summary_text()}
    (ROOT / "tests" / "golden.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print("wrote", len(out), "callers")
