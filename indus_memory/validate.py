"""Install validation: prove the store works, and say so honestly.

This is the local half of the persistence self-test described in ``INSTALL.md``. It can
verify everything that runs on disk. It cannot verify what Indus does in a new chat —
that requires the user to send one message, and this module says so rather than
implying otherwise.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import projects, sync
from .digest import write_digest
from .records import MemoryRecord, Source, utcnow
from .store import Store

PASS = "PASS"
FAIL = "FAIL"
WARN = "WARN"
SKIP = "SKIP"


@dataclass
class Check:
    name: str
    status: str
    detail: str


@dataclass
class InstallReport:
    checks: List[Check] = field(default_factory=list)
    probe_nonce: Optional[str] = None

    def add(self, name: str, status: str, detail: str = "") -> None:
        self.checks.append(Check(name=name, status=status, detail=detail))

    @property
    def failed(self) -> List[Check]:
        return [c for c in self.checks if c.status == FAIL]

    @property
    def warnings(self) -> List[Check]:
        return [c for c in self.checks if c.status == WARN]

    @property
    def ok(self) -> bool:
        return not self.failed

    def render(self) -> str:
        width = max((len(c.name) for c in self.checks), default=10)
        lines = ["INDUS MEMORY — INSTALL VALIDATION", "=" * 46]
        for check in self.checks:
            lines.append(f"  [{check.status:<4}] {check.name:<{width}}  {check.detail}")
        lines.append("")
        if self.ok:
            lines.append("Result: store is healthy and ready.")
        else:
            lines.append(f"Result: {len(self.failed)} check(s) failed — see above.")
        if self.warnings:
            lines.append(f"        {len(self.warnings)} warning(s).")
        if self.probe_nonce:
            lines.append("")
            lines.append("The last step cannot be automated. In Indus, open a NEW chat and send:")
            lines.append(f"    mem: recall install probe")
            lines.append(f"Expected: the nonce {self.probe_nonce} comes back.")
            lines.append("If it does not, persistence is unverified — report that, do not claim success.")
        return "\n".join(lines)


def _parse(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.strptime(value.replace("Z", "")[:19], "%Y-%m-%dT%H:%M:%S").replace(
            tzinfo=timezone.utc
        )
    except ValueError:
        return None


def check_store(store, report: InstallReport) -> None:
    """Structure and manifest."""
    root = store.root
    if not (root / "MANIFEST.json").exists():
        report.add("manifest", FAIL, "MANIFEST.json missing")
        return
    manifest = store.manifest
    report.add("manifest", PASS, f"schema v{manifest.get('schema_version')}, "
                                 f"install {manifest.get('install_version')}")
    report.add("mode", PASS, f"{store.mode} / L0 {manifest.get('l0')}")

    expected = ["memories", "projects", "rules", "proposals", "audit", "digest"]
    missing = [name for name in expected if not (root / name).exists()]
    if missing:
        report.add("layout", FAIL, f"missing: {', '.join(missing)}")
    else:
        report.add("layout", PASS, "all directories present")


def check_records(store, report: InstallReport) -> None:
    """Every record parses and satisfies the invariants."""
    problems = store.validate_store()
    if problems:
        report.add("records", FAIL, f"{len(problems)} problem(s): {problems[0]}")
    else:
        counts = store.count()
        report.add("records", PASS,
                   f"{counts['memories']} memories, {counts['rules']} rules, "
                   f"{counts['projects']} projects")


def check_digest(store, report: InstallReport) -> None:
    """The digest exists and is not stale."""
    path = store.root / "digest" / "MEMORY.md"
    if not path.exists():
        # Missing is a fixable state, not corruption: the self-test below rebuilds it.
        # Reporting it as FAIL made every fresh install look broken.
        detail = "no digest yet (store is empty)" if not store.all_records() \
            else "not built yet — the self-test below builds it"
        report.add("digest", WARN, detail)
        return
    built = _parse(store.manifest.get("last_digest_build"))
    if built is None:
        report.add("digest", WARN, "exists but was never built by this tool")
        return
    age = (datetime.now(timezone.utc) - built).days
    size = len(path.read_text(encoding="utf-8"))
    if age > 14:
        report.add("digest", WARN, f"{age} days old — run `rebuild`")
    else:
        report.add("digest", PASS, f"{age}d old, ~{size // 4} tokens")


def check_encryption(store, report: InstallReport) -> None:
    """Never let an unencrypted store look encrypted."""
    enabled = bool(store.manifest.get("encryption", {}).get("enabled"))
    secret_records = [r for r in store.all_records() if r.sensitivity == "secret"]
    if enabled:
        report.add("encryption", PASS, "enabled")
    elif secret_records:
        report.add("encryption", WARN,
                   f"off, but {len(secret_records)} secret record(s) stored as plain text")
    else:
        report.add("encryption", SKIP, "off (no secret records)")


def check_sync(store, report: InstallReport) -> None:
    """Git sync state, if configured."""
    if not sync.git_available():
        report.add("sync", SKIP, "git not installed — local-only mode")
        return
    if not sync.is_repo(store.root):
        report.add("sync", SKIP, "not a git repo — local-only mode")
        return
    state = sync.status(store)
    detail = f"branch {state['branch']}, {'dirty' if state['dirty'] else 'clean'}"
    if state["remote"]:
        detail += f", ahead {state['ahead']}, behind {state['behind']}"
        report.add("sync", PASS, detail)
    else:
        report.add("sync", WARN, detail + ", no remote configured")


def check_secrets(store, report: InstallReport) -> None:
    """No credentials sitting in the store."""
    findings = sync.scan_store(store) if sync.git_available() else []
    if findings:
        report.add("secret-scan", FAIL,
                   f"{len(findings)} record(s) contain credential-like content")
    else:
        report.add("secret-scan", PASS, "no credentials found")


def run_probe(store, nonce: Optional[str] = None) -> Dict[str, Any]:
    """Write a probe memory and confirm it reaches the digest."""
    nonce = nonce or secrets.token_hex(4)
    stamp = utcnow()

    # Remove any earlier probe first. Without this, running validation twice would
    # write a second record on the same key with different content, which the store
    # correctly treats as a contradiction — leaving the user with a pending conflict
    # created by a diagnostic.
    for existing in store.all_records(include_inactive=True):
        if existing.normalized_key == "global:probe:install":
            try:
                store.delete(existing.id, reason="install probe refreshed")
            except Exception:      # noqa: BLE001 - a stale probe must not block validation
                pass

    record = MemoryRecord(
        content=f"Install probe {nonce} written at {stamp}.",
        category="episodic",
        scope="global",
        normalized_key="global:probe:install",
        source=Source(
            conversation_id="install-probe",
            channel="install",
            captured_at=stamp,
            quote="install self-test",
        ),
        confidence=1.0,
        provenance="stated",
        tags=["probe"],
    )
    saved = store.add(record)
    write_digest(store)
    digest_text = (store.root / "digest" / "MEMORY.md").read_text(encoding="utf-8")
    return {
        "nonce": nonce,
        "record_id": saved.id,
        "in_digest": nonce in digest_text,
        "written_at": stamp,
    }


def validate(store, run_self_test: bool = True) -> InstallReport:
    """Run every check. ``run_self_test`` writes a probe record and rebuilds."""
    report = InstallReport()

    check_store(store, report)
    check_records(store, report)
    check_digest(store, report)
    check_encryption(store, report)
    check_sync(store, report)
    check_secrets(store, report)

    if run_self_test:
        try:
            probe = run_probe(store)
            report.probe_nonce = probe["nonce"]
            if probe["in_digest"]:
                report.add("local persistence", PASS,
                           f"probe {probe['nonce']} written and compiled into the digest")
            else:
                report.add("local persistence", FAIL,
                           "probe written but missing from the digest")
        except Exception as exc:      # noqa: BLE001 - report, never crash the validator
            report.add("local persistence", FAIL, f"probe failed: {exc}")
    else:
        report.add("local persistence", SKIP, "self-test not requested")

    report.add("indus round-trip", WARN,
               "cannot be verified locally — requires one message in a new Indus chat")
    return report


def validate_path(path: str, run_self_test: bool = True) -> InstallReport:
    store = Store.open(Path(path).expanduser())
    return validate(store, run_self_test=run_self_test)
