"""Build the static demo into dist/. Standard library only.

The shared rules and sample config are inlined into dist/data.js so the page
works when opened straight from disk (file://), with no server.
"""
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB, DIST, DATA = ROOT / "web", ROOT / "dist", ROOT / "receptionist" / "data"


def main():
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir()
    for name in ("index.html", "styles.css", "app.js", "logic.js"):
        shutil.copy(WEB / name, DIST / name)
    rules = json.loads((DATA / "rules.json").read_text(encoding="utf-8"))
    config = json.loads((DATA / "sample_config.json").read_text(encoding="utf-8"))
    (DIST / "data.js").write_text(
        "window.G2_RULES = %s;\nwindow.G2_CONFIG = %s;\n" % (json.dumps(rules, ensure_ascii=False), json.dumps(config, ensure_ascii=False)),
        encoding="utf-8",
    )
    print("built", sorted(p.name for p in DIST.iterdir()))


if __name__ == "__main__":
    main()
