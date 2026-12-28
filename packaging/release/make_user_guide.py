"""10.0 dev.6: docs/ABHIFY_USER_GUIDE.md from the in-app guide (frontend/app-guide.md, the same text Abhi uses to answer
"how do I ..."), so the written guide and the app's own help never disagree. Run from the repo root:
  py -3.11 packaging/release/make_user_guide.py
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def render(md: str, version: str) -> str:
    out = [f"# Abhify.AI {version}: user guide", "",
           "This guide is made from the app's own help (`frontend/app-guide.md`), which Abhi also uses to answer \"how do I ...\" questions. "
           "Android, Windows and the Web are separate apps; where a part works only on one of them, the text says so.", ""]
    for line in md.replace("\r\n", "\n").split("\n"):
        if line.startswith("# ") or line.startswith("keys:"):
            continue
        out.append(line)
    return "\n".join(out).rstrip() + "\n"


def main() -> None:
    import re
    version = re.search(r'__version__ = "([^"]+)"', (ROOT / "backend" / "version.py").read_text(encoding="utf-8")).group(1)
    text = render((ROOT / "frontend" / "app-guide.md").read_text(encoding="utf-8"), version)
    (ROOT / "docs" / "ABHIFY_USER_GUIDE.md").write_bytes(text.encode("utf-8"))
    print(f"wrote docs/ABHIFY_USER_GUIDE.md ({text.count(chr(10) + '## ')} sections)")


if __name__ == "__main__":
    main()
