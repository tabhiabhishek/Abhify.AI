"""10.1 (F2): make backup fixtures by RUNNING an earlier release's own backend code, with fake data in a temporary folder.

  python tests/make_legacy_backups.py <path to that release's backend folder> <label, e.g. 9.8.0>

Run it with the same Python as the tests. It writes, into tests/data/legacy_backups/:
  windows-<label>.zip   the plain full backup (local_file_service.create_backup) of that release
  windows-<label>.abx   the encrypted chats/memories backup (datasync_service.create_backup), passphrase PASSPHRASE
and a line in tests/data/legacy_backups/README.md saying which commit made them. Fake data only.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PASSPHRASE = "legacy fixture passphrase"
HERE = Path(__file__).resolve().parent
OUT = HERE / "data" / "legacy_backups"

CHILD = r'''
import json, os, sys
sys.path.insert(0, os.environ["OLD_BACKEND"])
import local_file_service as lfs
lfs.ensure_layout()
import database as db
db.migrate()
import memory_service as mem
cid = mem.ensure_conversation(None, "Fixture chat about Rust lifetimes")
mem.add_message(cid, "user", "Explain borrowing in Rust (fake fixture text)")
mem.add_message(cid, "assistant", "Borrowing lets code use a value without owning it (fake fixture answer).")
mem.add_memory("I am learning Rust for a fake fixture project")
from version import __version__
z = lfs.create_backup("fixture", schema_version=db.SCHEMA_VERSION)
out = {"zip": str(z), "version": __version__, "schema": db.SCHEMA_VERSION}
try:
    import datasync_service as ds
    r = ds.create_backup(os.environ["FIX_PASS"], list(ds.CATEGORY_KINDS))
    out["abx"] = str(lfs.backups_dir() / r["name"])
except Exception as e:
    out["abx_error"] = f"{type(e).__name__}: {e}"
print("RESULT " + json.dumps(out))
'''


def main() -> None:
    old_backend, label = Path(sys.argv[1]).resolve(), sys.argv[2]
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "OLD_BACKEND": str(old_backend), "ABHIFY_DATA_DIR": str(Path(tmp) / "AbhifyAI"),
               "FIX_PASS": PASSPHRASE, "PYTHONDONTWRITEBYTECODE": "1"}
        env.pop("DATA_DIR", None)
        r = subprocess.run([sys.executable, "-c", CHILD], cwd=old_backend, env=env, capture_output=True, text=True, timeout=600)
        line = next((x for x in r.stdout.splitlines() if x.startswith("RESULT ")), None)
        if not line:
            raise SystemExit(f"the {label} backend failed:\n{r.stdout[-2000:]}\n{r.stderr[-4000:]}")
        res = json.loads(line[7:])
        shutil.copy2(res["zip"], OUT / f"windows-{label}.zip")
        made = [f"windows-{label}.zip"]
        if res.get("abx"):
            shutil.copy2(res["abx"], OUT / f"windows-{label}.abx")
            made.append(f"windows-{label}.abx")
    note = (f"- {', '.join(made)}: made by running Abhify.AI {res['version']}'s own backend code (database schema v{res['schema']}) "
            f"with fake data{'' if res.get('abx') else ' (no .abx: ' + res.get('abx_error', '') + ')'}.\n")
    readme = OUT / "README.md"
    text = readme.read_text(encoding="utf-8") if readme.exists() else (
        "# Backups made by earlier releases (fake data)\n\nUsed by tests/test_legacy_restore_101.py. The .abx passphrase is "
        f"`{PASSPHRASE}`. Made with tests/make_legacy_backups.py.\n\n")
    if note not in text:
        readme.write_text(text + note, encoding="utf-8", newline="\n")
    print(note.strip())


if __name__ == "__main__":
    main()
