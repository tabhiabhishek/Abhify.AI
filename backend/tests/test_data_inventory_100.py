"""10.0 dev.1 (approved D1, the 9.9.1 data-safety fix): every file and folder the Windows app writes into data/ is either
in the backup (BACKUP_INCLUDE) or listed in BACKUP_EXCLUDED with a reason, and a backup restores every included item.
The 10.0 audit found transcripts, workflows, agent runs and reminders missing; this test fails on the next such gap."""
import json
import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
WRITERS = re.compile(r'data_dir\(\) / "([^"]+)"|productivity\._(?:save|load|file)\("([^"]+)"|\b_(?:save|load|file)\("([^"]+\.json)"')


def _written_names() -> set[str]:
    names: set[str] = set()
    for f in BACKEND.glob("*.py"):
        for m in WRITERS.finditer(f.read_text(encoding="utf-8")):
            names.add("data/" + next(g for g in m.groups() if g))
    return names


def test_every_data_writer_is_backed_up_or_excluded_with_a_reason():
    import local_file_service as lfs
    covered = set(lfs.BACKUP_INCLUDE) | set(lfs.BACKUP_EXCLUDED)
    found = _written_names()
    assert len(found) >= 20, sorted(found)                     # the scan really finds the writers
    missing = sorted(n for n in found if not any(n == c or n.startswith(c + "/") for c in covered))
    assert missing == [], f"not in BACKUP_INCLUDE or BACKUP_EXCLUDED: {missing}"
    assert all(len(r) > 10 for r in lfs.BACKUP_EXCLUDED.values())
    assert not set(lfs.BACKUP_INCLUDE) & set(lfs.BACKUP_EXCLUDED)
    for item in ("data/transcripts", "data/workflows.json", "data/agent_runs.json", "data/reminders.json"):
        assert item in lfs.BACKUP_INCLUDE, item                 # the four gaps the 10.0 audit found


def test_a_backup_restores_every_included_item(data_root):
    import local_file_service as lfs
    made = {}
    for rel in lfs.BACKUP_INCLUDE:
        if rel == "config" or rel.endswith(".db"):
            continue
        p = lfs.root() / rel
        if p.suffix == ".json":
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps({"from": rel}), encoding="utf-8")
            made[rel] = p.read_text(encoding="utf-8")
        else:
            p.mkdir(parents=True, exist_ok=True)
            (p / "item.json").write_text(json.dumps({"from": rel}), encoding="utf-8")
            made[rel + "/item.json"] = (p / "item.json").read_text(encoding="utf-8")
    zip_path = lfs.create_backup("inventory")
    for rel in made:                                             # the data changes after the backup
        (lfs.root() / rel).write_text("changed", encoding="utf-8")
    lfs.stage_restore(zip_path, max_schema=99)
    r = lfs.apply_pending_restore()
    assert r is not None
    for rel, content in made.items():
        assert (lfs.root() / rel).read_text(encoding="utf-8") == content, rel
    # 10.1 (owner decision): the data replaced by a restore is kept as an encrypted safety copy (this Windows account)
    import zipfile
    import safety_copy
    kept = Path(r["previous_data"])
    opened = kept.with_suffix(".check.zip")
    safety_copy.open_to_zip(kept, opened)
    try:
        assert zipfile.ZipFile(opened).read("data/transcripts/item.json").decode("utf-8") == "changed"
    finally:
        opened.unlink()
