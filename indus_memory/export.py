"""Export a portable bundle — the user owns their memory and can leave with it."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List

from .digest import build_digest
from .records import utcnow


def export_store(store, destination: os.PathLike | str, include_secret: bool = True) -> Path:
    """Write a self-describing export directory.

    ``include_secret=False`` omits records marked ``sensitivity: secret`` — the
    honest choice when the export might be shared.
    """
    dest = Path(destination).expanduser().resolve()
    dest.mkdir(parents=True, exist_ok=True)

    records = [r for r in store.all_records() if r.is_active]
    if not include_secret:
        records = [r for r in records if r.sensitivity != "secret"]

    memories = [r.to_dict() for r in records if r.category != "rule"]
    rules = [r.to_dict() for r in records if r.category == "rule"]
    proposals: List[Dict[str, Any]] = []
    for name in ("pending.jsonl", "rejected.jsonl"):
        path = store.root / "proposals" / name
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line:
                    proposals.append(json.loads(line))

    (dest / "memories.json").write_text(
        json.dumps(memories, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    with (dest / "memories.jsonl").open("w", encoding="utf-8") as fh:
        for record in memories:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    (dest / "rules.json").write_text(
        json.dumps(rules, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (dest / "proposals.json").write_text(
        json.dumps(proposals, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    with (dest / "audit.jsonl").open("w", encoding="utf-8") as fh:
        for entry in store.audit_log():
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")

    (dest / "MEMORY.md").write_text(build_digest(store), encoding="utf-8")

    (dest / "README.md").write_text(
        "# Indus Memory export\n\n"
        f"Exported: {utcnow()}\n\n"
        "| File | Contents |\n|---|---|\n"
        "| `memories.json` | All active memories, as an array |\n"
        "| `memories.jsonl` | The same, one record per line |\n"
        "| `rules.json` | Approved behavioural rules |\n"
        "| `proposals.json` | All rule proposals and their outcomes |\n"
        "| `audit.jsonl` | Full change log |\n"
        "| `MEMORY.md` | The digest, human-readable |\n\n"
        "Records marked `sensitivity: secret` are included unless you exported with "
        "`--no-secret`. There is no encryption in this export — store it accordingly.\n",
        encoding="utf-8",
    )

    store._audit("store.exported", str(dest),
                 note=f"{len(memories)} memories, {len(rules)} rules")
    return dest
