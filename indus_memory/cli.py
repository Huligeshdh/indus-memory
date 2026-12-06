"""Command-line interface for the local store.

Usage::

    indus-memory init ~/.indus-memory
    indus-memory add ~/.indus-memory --category personal --key "global:communication:verbosity" \
        --content "Prefers concise answers with no preamble" --quote "just the short version"
    indus-memory search ~/.indus-memory "how do I like answers"
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from . import benchmark as bench_mod
from . import consolidate as consolidate_mod
from . import agent as agent_mod
from . import learning, projects, sync
from . import validate as validate_mod
from .digest import build_boot_block, write_digest
from .extract import Extractor, Turn, parse_transcript
from .export import export_store
from .query import explain, search
from .records import (
    MemoryRecord,
    RuleProposal,
    Source,
    ValidationError,
    scan_secrets,
    utcnow,
)
from .store import ConflictError, NotFoundError, Store, StoreError

DEFAULT_PATH = "~/.indus-memory"


# ------------------------------------------------------------------------ rendering


def _print_record(record: MemoryRecord, score: Optional[float] = None) -> None:
    flags = []
    if record.validity.status != "active":
        flags.append(record.validity.status.upper())
    if record.provenance == "inferred":
        flags.append("UNCONFIRMED")
    if record.sensitivity == "secret":
        flags.append("SECRET")
    flag_text = f"  [{' '.join(flags)}]" if flags else ""
    head = f"{record.id}  {record.category}/{record.scope}"
    if score is not None:
        head += f"  score={score:.2f}"
    print(f"{head}{flag_text}")
    print(f"  {record.content}")
    print(f"  key: {record.normalized_key}  confidence: {record.confidence}"
          f"  {record.provenance}  created: {record.created_at[:10]}")


def _err(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


# ------------------------------------------------------------------------- commands


def cmd_init(args: argparse.Namespace) -> int:
    store = Store.init(args.path, mode=args.mode, l0=args.l0, overwrite=args.force)
    print(f"Store created: {store.root}")
    print(f"  mode: {store.mode}   L0: {store.manifest.get('l0')}")
    print("Next: `indus-memory add <path> ...` or run the agent install.")
    return 0


def cmd_add(args: argparse.Namespace) -> int:
    store = Store.open(args.path)

    hits = scan_secrets(args.content)
    if hits:
        return _err(
            f"content looks like a credential ({', '.join(hits)}). "
            "Store a reference instead, e.g. 'the staging key is in the password manager'."
        )

    record = MemoryRecord(
        content=args.content,
        category=args.category,
        scope=args.scope,
        normalized_key=args.key,
        source=Source(
            conversation_id=args.conversation or "cli",
            channel="cli",
            captured_at=utcnow(),
            quote=args.quote,
        ),
        confidence=args.confidence,
        provenance=args.provenance,
        sensitivity=args.sensitivity,
        language=args.language,
        tags=args.tags or [],
    )
    saved = store.add(record)

    if saved.id != record.id:
        print(f"Duplicate folded into {saved.id} (mentions: {saved.mention_count})")
    elif saved.validity.status == "pending_supersession":
        print(f"Saved as {saved.id} — CONFLICT: {saved.normalized_key} already has an "
              "active record.")
        print("  Resolve with: indus-memory conflict <path> --resolve "
              f"{saved.id} --keep new|old")
    else:
        print(f"Saved {saved.id}")
    _print_record(saved)
    return 0


def cmd_get(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    _print_record(store.get(args.id))
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    records = store.all_records(include_inactive=args.all)
    if args.category:
        records = [r for r in records if r.category == args.category]
    if args.scope:
        records = [r for r in records if r.scope == args.scope]
    if not records:
        print("No records.")
        return 0
    for record in records:
        _print_record(record)
        print()
    print(f"{len(records)} record(s)")
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    results = search(
        store.all_records(include_inactive=args.all),
        args.query,
        active_scope=args.scope,
        limit=args.limit,
        include_inactive=args.all,
    )
    if not results:
        print("No relevant memories. That is a valid answer — nothing was invented.")
        return 0
    for record, score in results:
        _print_record(record, score)
        if args.explain:
            factors = explain(record, args.query, args.scope)
            print("  " + "  ".join(f"{k}={v:.2f}" for k, v in factors.items()))
        print()
    return 0


def cmd_history(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    versions = store.history(args.id)
    print(f"{len(versions)} version(s) of {args.id}")
    for version in versions:
        print(f"\n  {version.updated_at}  status={version.validity.status}"
              f"  confidence={version.confidence}")
        print(f"  {version.content}")
    return 0


def cmd_update(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    changes = {}
    for field in ("content", "confidence", "provenance", "sensitivity", "language"):
        value = getattr(args, field, None)
        if value is not None:
            changes[field] = value
    if args.tags is not None:
        changes["tags"] = args.tags
    if not changes:
        return _err("nothing to update; pass at least one field")
    record = store.update(args.id, **changes)
    print(f"Updated {record.id} (version appended, history preserved)")
    _print_record(record)
    return 0


def cmd_delete(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    record = store.get(args.id)
    if not args.yes:
        print(f"About to delete: {record.id} — {record.content[:80]}")
        print("This removes every version from the store. Re-run with --yes to confirm.")
        return 1
    store.delete(args.id, reason=args.reason)
    print(f"Deleted {args.id}. Tombstone written to the audit log.")
    return 0


def cmd_conflict(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    if not args.resolve:
        pending = store.pending_conflicts()
        if not pending:
            print("No conflicts.")
            return 0
        for record in pending:
            _print_record(record)
            print()
        return 0
    result = store.resolve_supersession(args.resolve, keep=args.keep)
    print(json.dumps(result, indent=2))
    return 0


def cmd_rebuild(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    path = write_digest(store)
    text = path.read_text(encoding="utf-8")
    print(f"Digest rebuilt: {path}")
    print(f"  ~{len(text) // 4} tokens, {len(text.splitlines())} lines")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    counts = store.count()
    problems = store.validate_store()
    print(f"Store: {store.root}")
    print(f"  mode: {store.mode}   L0: {store.manifest.get('l0')}")
    print(f"  memories: {counts['memories']}   rules: {counts['rules']}"
          f"   projects: {counts['projects']}   versions: {counts['total_versions']}")
    print(f"  pending proposals: {len(store.pending_proposals())}"
          f"   conflicts: {len(store.pending_conflicts())}")
    print(f"  last digest build: {store.manifest.get('last_digest_build') or 'never'}")
    print(f"  encryption: {store.manifest.get('encryption', {}).get('enabled')}")
    if problems:
        print(f"  INTEGRITY: {len(problems)} problem(s)")
        for problem in problems:
            print(f"    - {problem}")
        return 1
    print("  integrity: ok")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    problems = store.validate_store()
    if not problems:
        print("Store is valid. All invariants hold.")
        return 0
    for problem in problems:
        print(f"- {problem}")
    return 1


def cmd_export(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    dest = export_store(store, args.destination, include_secret=not args.no_secret)
    print(f"Exported to {dest}")
    return 0


def cmd_backup(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    archive = store.backup(args.destination)
    print(f"Backup written: {archive}")
    return 0


def cmd_restore(args: argparse.Namespace) -> int:
    dest = Store.restore(args.archive, args.path, force=args.force)
    print(f"Restored to {dest}")
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    entries = store.audit_log()
    for entry in entries[-args.limit:]:
        print(f"{entry.get('at')}  {entry.get('action'):<20} {entry.get('target')}"
              f"  {entry.get('note') or ''}")
    print(f"\n{len(entries)} entries")
    return 0


def cmd_propose(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    proposal = RuleProposal(
        trigger=args.trigger,
        mistake=args.mistake or "",
        correct_behaviour=args.behaviour,
        scope=args.scope,
        evidence_quote=args.quote or "",
        confidence=args.confidence,
    )
    store.add_proposal(proposal)
    print(f"Proposal {proposal.id} saved as PENDING. It is not active.")
    print(f"  When: {proposal.trigger}")
    print(f"  Then: {proposal.correct_behaviour}")
    print(f"Approve with: indus-memory approve <path> {proposal.id}")
    return 0


def cmd_proposals(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    pending = store.pending_proposals()
    if not pending:
        print("No pending proposals.")
        return 0
    for proposal in pending:
        print(f"{proposal.id}  [{proposal.scope}]  confidence={proposal.confidence}")
        print(f"  When: {proposal.trigger}")
        print(f"  Then: {proposal.correct_behaviour}")
        print(f"  Evidence: {proposal.evidence_quote or '(none)'}")
        print()
    return 0


def cmd_approve(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    if not args.yes:
        proposal = next((p for p in store.pending_proposals() if p.id == args.id), None)
        if proposal is None:
            return _err(f"no pending proposal with id {args.id!r}")
        print("About to activate a behavioural rule:")
        print(f"  When: {proposal.trigger}")
        print(f"  Then: {proposal.correct_behaviour}")
        print("Re-run with --yes to confirm. Nothing was saved.")
        return 1
    rule = learning.apply_approved(store, args.id, confirmed=True, note=args.note or "")
    print(f"Rule activated: {rule.id}")
    print(f"  {rule.content}")
    return 0


def cmd_reject(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    store.decide_proposal(args.id, "reject", note=args.note or "")
    print(f"Proposal {args.id} rejected. It will not be resurfaced.")
    return 0


def cmd_rules(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    rules = store.active_rules()
    if not rules:
        print("No active rules.")
        return 0
    for rule in rules:
        print(f"{rule.id}  [{rule.scope}]  approved {rule.approval.approved_at}")
        print(f"  {rule.content}")
    return 0


def cmd_boot(args: argparse.Namespace) -> int:
    """Print the paste-ready block for a new Indus chat."""
    store = Store.open(args.path)
    block = build_boot_block(store)
    if args.save:
        path = store.root / "digest" / "BOOT.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(block, encoding="utf-8")
        print(f"Written to {path}\n", file=sys.stderr)
    print(block)
    return 0


def cmd_repair(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    changes = store.repair_keys(dry_run=args.dry_run)
    if not changes:
        print("All scopes and keys conform. Nothing to repair.")
        return 0
    skipped = [c for c in changes if not c.get("ok", True)]
    for change in changes:
        print(f"{change['id']}")
        if change.get("ok", True):
            if change["old_scope"] != change["new_scope"]:
                print(f"  scope: {change['old_scope']} -> {change['new_scope']}")
            print(f"  key:   {change['old_key']} -> {change['new_key']}")
        else:
            print(f"  SKIPPED — {change.get('error')}")
    verb = "would be repaired" if args.dry_run else "repaired"
    print(f"\n{len(changes) - len(skipped)} record(s) {verb}, {len(skipped)} skipped.")
    if not args.dry_run:
        problems = store.validate_store()
        print("integrity:", "ok" if not problems else problems)
    return 0


def cmd_extract(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    if args.file:
        raw = Path(args.file).read_text(encoding="utf-8")
        turns = parse_transcript(raw) or [Turn("user", raw)]
    else:
        turns = [Turn("user", args.text or "")]

    candidates = Extractor(project=args.project).extract(turns)
    if not candidates:
        print("No candidates found. Nothing was invented and nothing was saved.")
        return 0

    print(f"{len(candidates)} candidate(s):")
    for index, candidate in enumerate(candidates, 1):
        label = "RULE PROPOSAL" if candidate.kind == "proposal" else candidate.category
        print(f"\n{index}. [{label}] {candidate.content}")
        if candidate.kind == "record":
            print(f"   key: {candidate.normalized_key}  lang: {candidate.language}"
                  f"  conf: {candidate.confidence}  sens: {candidate.sensitivity}")
        else:
            # Proposals are keyed by trigger, not by a memory key; showing one is noise.
            print(f"   lang: {candidate.language}  conf: {candidate.confidence}"
                  f"  scope: {candidate.scope}")
        print(f"   quote: {candidate.quote}")

    if not args.save:
        print("\nNothing saved. Re-run with --save to keep these.")
        return 0

    saved_records = saved_proposals = 0
    for candidate in candidates:
        if candidate.kind == "proposal":
            store.add_proposal(candidate.to_proposal())
            saved_proposals += 1
        else:
            store.add(candidate.to_record(conversation_id=args.conversation or "cli"))
            saved_records += 1

    print(f"\nSaved {saved_records} record(s); {saved_proposals} proposal(s) awaiting approval.")
    if saved_proposals:
        print("Proposals are NOT active. Review with `proposals`, then `approve <id> --yes`.")
    return 0


def cmd_consolidate(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    report = consolidate_mod.consolidate(
        store,
        episodic_retention_days=args.retention,
        dry_run=args.dry_run,
    )
    print(("DRY RUN — nothing written. " if args.dry_run else "") + report.summary())
    for detail in report.details:
        print(f"  {detail}")
    if not args.dry_run and (report.merged or report.expired):
        write_digest(store)
        print("Digest rebuilt.")
    return 0


def cmd_projects(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    listed = projects.list_projects(store, include_closed=args.all)
    if not listed:
        print("No projects. Create one with `project-new <path> <slug>`.")
        return 0
    for project in listed:
        print(projects.summary(project))
        if project.description:
            print(f"  {project.description}")
    return 0


def cmd_project_new(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    if projects.exists(store, args.slug):
        print(f"Project {args.slug} already exists.")
        return 0
    project = projects.ensure(store, args.slug, description=args.description or "")
    print(f"Created project {project.slug}")
    print(f"  {store.root / 'projects' / project.slug}")
    return 0


def cmd_project_show(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    project = projects.load(store, args.slug)
    print(f"{project.name} ({project.slug}) — {project.status}")
    if project.description:
        print(f"  {project.description}")
    print(f"  last touched: {project.updated_at}")
    if project.open_issues:
        print("  open issues:")
        for issue in project.open_issues:
            print(f"    - {issue}")
    if project.decisions:
        print("  decisions:")
        for decision in project.decisions[-5:]:
            line = f"    - {decision.get('at')} {decision.get('decision')}"
            if decision.get("rejected"):
                line += f" (rejected: {decision['rejected']})"
            print(line)
    return 0


def cmd_project_update(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    if not any([args.description, args.name, args.status]):
        return _err("pass at least one of --description, --name, --status")
    project = projects.update_project(
        store, args.slug,
        description=args.description,
        name=args.name,
        status=args.status,
    )
    print(f"Updated {project.slug}")
    print(f"  description: {project.description or '(none)'}")
    print(f"  status: {project.status}")
    return 0


def cmd_project_decision(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    project = projects.load(store, args.slug)
    project.add_decision(args.decision, reason=args.reason or "", rejected=args.rejected or "")
    projects.save(store, project)
    print(f"Recorded decision on {project.slug}")
    if args.rejected:
        print(f"  rejected alternative kept: {args.rejected}")
    return 0


def cmd_project_issue(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    project = projects.load(store, args.slug)
    if args.close:
        if project.close_issue(args.close):
            projects.save(store, project)
            print(f"Closed issue on {project.slug}")
        else:
            print(f"No open issue matching {args.close!r}")
            return 1
        return 0
    if not args.add:
        return _err("pass --add <issue> or --close <issue>")
    project.add_issue(args.add)
    projects.save(store, project)
    print(f"Added issue to {project.slug}: {args.add}")
    return 0


def cmd_learn(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    proposal = learning.draft_proposal(args.text or "", scope=args.scope)
    if proposal is None:
        print("That does not look like a behavioural correction. Nothing drafted.")
        return 0
    store.add_proposal(proposal)
    print(f"Proposal {proposal.id} saved as PENDING — it is not active.")
    print(f"  When: {proposal.trigger}")
    print(f"  Then: {proposal.correct_behaviour}")
    print(f"  Evidence: {proposal.evidence_quote}")
    print(f"Activate with: approve <path> {proposal.id} --yes")
    return 0


def cmd_promote(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    try:
        proposal = learning.promote_record(
            store, args.id, trigger=args.trigger, scope=args.scope,
            behaviour=args.behaviour,
        )
    except NotFoundError as exc:
        return _err(str(exc))
    print(f"Proposal {proposal.id} created from {args.id} — PENDING, not active.")
    print(f"  When: {proposal.trigger}")
    print(f"  Then: {proposal.correct_behaviour}")
    print(f"  Evidence: {proposal.evidence_quote}")
    print(f"Activate with: approve <path> {proposal.id} --yes")
    return 0


def cmd_recurrence(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    rows = learning.recurrence_summary(store)
    if not rows:
        print("No active rules.")
        return 0
    for row in rows:
        print(f"{row['rule_id']}  violations={row['violations']}")
        print(f"  {row['rule']}")
    flagged = learning.rules_that_need_revision(store)
    if flagged:
        print(f"\n{len(flagged)} rule(s) broken repeatedly — consider revising them.")
    return 0


def cmd_sync_init(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    result = sync.init(store, remote=args.remote)
    print(f"git repository ready at {result['root']}")
    print(f"  branch: {result['branch']}   committed: {result['committed']}")
    if result["remote"]:
        print(f"  remote: {result['remote']}")
    return 0


def cmd_sync_status(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    print(sync.summary(store))
    state = sync.status(store)
    if state["repo"]:
        print(f"  changed files: {state.get('changed_files', 0)}")
    return 0


def cmd_sync_push(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    result = sync.push(store, message=args.message)
    print(f"Pushed to origin/{result['branch']} ({result['files']} file(s))")
    return 0


def cmd_sync_pull(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    result = sync.pull(store)
    if not result.get("pulled"):
        print(f"Nothing to pull: {result.get('reason')}")
        return 0
    if result.get("conflicts"):
        print(f"Merged with conflicts resolved by keeping both sides: {', '.join(result['conflicts'])}")
    else:
        print("Pulled cleanly.")
    return 0


def cmd_sync_clone(args: argparse.Namespace) -> int:
    path = sync.clone(args.remote, args.path)
    print(f"Cloned to {path}")
    return 0


def cmd_agent_prompt(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    prompt = agent_mod.build_agent_prompt(store, agent_name=args.name)
    if args.save:
        path = agent_mod.write_agent_prompt(store, agent_name=args.name)
        print(f"Written to {path}\n", file=sys.stderr)
    print(prompt)
    return 0


def cmd_bench(args: argparse.Namespace) -> int:
    dataset = bench_mod.load_dataset()
    report = bench_mod.evaluate(dataset, k=args.k)
    print(bench_mod.format_report(report, verbose=args.verbose))
    return 0


def cmd_validate_install(args: argparse.Namespace) -> int:
    store = Store.open(args.path)
    report = validate_mod.validate(store, run_self_test=not args.no_probe)
    print(report.render())
    return 0 if report.ok else 1


# ---------------------------------------------------------------------------- parser


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="indus-memory",
        description="Local store for Indus Memory — persistent, auditable, yours.",
    )
    parser.add_argument("--version", action="version", version=f"indus-memory {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="create a new store")
    p.add_argument("path", nargs="?", default=DEFAULT_PATH)
    p.add_argument("--mode", default="local", choices=["write", "packet", "local"])
    p.add_argument("--l0", default="paste", choices=["kb", "kb-read", "paste"])
    p.add_argument("--force", action="store_true", help="replace a non-empty directory")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("add", help="add a memory")
    p.add_argument("path")
    p.add_argument("--content", required=True)
    p.add_argument("--key", required=True, help="e.g. global:communication:verbosity")
    p.add_argument("--category", default="episodic",
                   choices=["personal", "episodic", "project", "decision"])
    p.add_argument("--scope", default="global")
    p.add_argument("--quote", required=True, help="verbatim user words")
    p.add_argument("--conversation", default=None)
    p.add_argument("--provenance", default="stated",
                   choices=["stated", "confirmed", "inferred"])
    p.add_argument("--confidence", type=float, default=0.9)
    p.add_argument("--sensitivity", default="private",
                   choices=["public", "private", "secret"])
    p.add_argument("--language", default="en")
    p.add_argument("--tags", nargs="*", default=[])
    p.set_defaults(func=cmd_add)

    p = sub.add_parser("get", help="show one record")
    p.add_argument("path")
    p.add_argument("id")
    p.set_defaults(func=cmd_get)

    p = sub.add_parser("list", help="list records")
    p.add_argument("path")
    p.add_argument("--category", default=None)
    p.add_argument("--scope", default=None)
    p.add_argument("--all", action="store_true", help="include inactive records")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("search", help="rank records against a query")
    p.add_argument("path")
    p.add_argument("query")
    p.add_argument("--scope", default=None)
    p.add_argument("--limit", type=int, default=8)
    p.add_argument("--all", action="store_true")
    p.add_argument("--explain", action="store_true", help="show score factors")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("history", help="show every version of a record")
    p.add_argument("path")
    p.add_argument("id")
    p.set_defaults(func=cmd_history)

    p = sub.add_parser("update", help="append a new version of a record")
    p.add_argument("path")
    p.add_argument("id")
    p.add_argument("--content")
    p.add_argument("--confidence", type=float)
    p.add_argument("--provenance", choices=["stated", "confirmed", "inferred"])
    p.add_argument("--sensitivity", choices=["public", "private", "secret"])
    p.add_argument("--language")
    p.add_argument("--tags", nargs="*")
    p.set_defaults(func=cmd_update)

    p = sub.add_parser("delete", help="delete a record and tombstone it")
    p.add_argument("path")
    p.add_argument("id")
    p.add_argument("--reason", default="user requested")
    p.add_argument("--yes", action="store_true", help="confirm deletion")
    p.set_defaults(func=cmd_delete)

    p = sub.add_parser("conflict", help="list or resolve contradictions")
    p.add_argument("path")
    p.add_argument("--resolve", default=None, metavar="ID")
    p.add_argument("--keep", default="new", choices=["new", "old"])
    p.set_defaults(func=cmd_conflict)

    p = sub.add_parser("rebuild", help="recompile the digest")
    p.add_argument("path")
    p.set_defaults(func=cmd_rebuild)

    p = sub.add_parser("status", help="store health")
    p.add_argument("path")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("validate", help="check store invariants")
    p.add_argument("path")
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("export", help="export a portable bundle")
    p.add_argument("path")
    p.add_argument("destination")
    p.add_argument("--no-secret", action="store_true")
    p.set_defaults(func=cmd_export)

    p = sub.add_parser("backup", help="write a zip snapshot")
    p.add_argument("path")
    p.add_argument("destination")
    p.set_defaults(func=cmd_backup)

    p = sub.add_parser("restore", help="restore from a snapshot")
    p.add_argument("archive")
    p.add_argument("path")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_restore)

    p = sub.add_parser("audit", help="show the change log")
    p.add_argument("path")
    p.add_argument("--limit", type=int, default=30)
    p.set_defaults(func=cmd_audit)

    p = sub.add_parser("propose", help="propose a behavioural rule")
    p.add_argument("path")
    p.add_argument("--trigger", required=True)
    p.add_argument("--behaviour", required=True)
    p.add_argument("--mistake", default="")
    p.add_argument("--quote", default="")
    p.add_argument("--scope", default="global")
    p.add_argument("--confidence", type=float, default=0.8)
    p.set_defaults(func=cmd_propose)

    p = sub.add_parser("proposals", help="list pending proposals")
    p.add_argument("path")
    p.set_defaults(func=cmd_proposals)

    p = sub.add_parser("approve", help="approve a proposal (requires --yes)")
    p.add_argument("path")
    p.add_argument("id")
    p.add_argument("--note", default="")
    p.add_argument("--yes", action="store_true", help="confirm activation")
    p.set_defaults(func=cmd_approve)

    p = sub.add_parser("reject", help="reject a proposal")
    p.add_argument("path")
    p.add_argument("id")
    p.add_argument("--note", default="")
    p.set_defaults(func=cmd_reject)

    p = sub.add_parser("rules", help="list active rules")
    p.add_argument("path")
    p.set_defaults(func=cmd_rules)

    p = sub.add_parser("boot", help="print the paste-ready block for a new chat")
    p.add_argument("path")
    p.add_argument("--save", action="store_true", help="also write digest/BOOT.md")
    p.set_defaults(func=cmd_boot)

    p = sub.add_parser("repair", help="fix non-conforming scopes and keys")
    p.add_argument("path")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_repair)

    p = sub.add_parser("extract", help="find candidate memories in text or a transcript")
    p.add_argument("path")
    p.add_argument("--text", default=None)
    p.add_argument("--file", default=None)
    p.add_argument("--project", default=None)
    p.add_argument("--conversation", default=None)
    p.add_argument("--save", action="store_true", help="save the candidates")
    p.set_defaults(func=cmd_extract)

    p = sub.add_parser("consolidate", help="merge duplicates and expire stale episodes")
    p.add_argument("path")
    p.add_argument("--retention", type=int, default=365)
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_consolidate)

    p = sub.add_parser("projects", help="list projects")
    p.add_argument("path")
    p.add_argument("--all", action="store_true")
    p.set_defaults(func=cmd_projects)

    p = sub.add_parser("project-new", help="create a project")
    p.add_argument("path")
    p.add_argument("slug")
    p.add_argument("--description", default="")
    p.set_defaults(func=cmd_project_new)

    p = sub.add_parser("project-show", help="show a project's state")
    p.add_argument("path")
    p.add_argument("slug")
    p.set_defaults(func=cmd_project_show)

    p = sub.add_parser("project-update", help="change a project's description or status")
    p.add_argument("path")
    p.add_argument("slug")
    p.add_argument("--description", default=None)
    p.add_argument("--name", default=None)
    p.add_argument("--status", default=None)
    p.set_defaults(func=cmd_project_update)

    p = sub.add_parser("project-decision", help="record a decision on a project")
    p.add_argument("path")
    p.add_argument("slug")
    p.add_argument("--decision", required=True)
    p.add_argument("--reason", default="")
    p.add_argument("--rejected", default="")
    p.set_defaults(func=cmd_project_decision)

    p = sub.add_parser("project-issue", help="add or close a project issue")
    p.add_argument("path")
    p.add_argument("slug")
    p.add_argument("--add", default=None)
    p.add_argument("--close", default=None)
    p.set_defaults(func=cmd_project_issue)

    p = sub.add_parser("learn", help="draft a rule proposal from a correction")
    p.add_argument("path")
    p.add_argument("--text", required=True)
    p.add_argument("--scope", default="global")
    p.set_defaults(func=cmd_learn)

    p = sub.add_parser("promote", help="turn a behavioural memory into a rule proposal")
    p.add_argument("path")
    p.add_argument("id")
    p.add_argument("--trigger", default=None)
    p.add_argument("--scope", default=None)
    p.add_argument("--behaviour", default=None, help="override the rule wording")
    p.set_defaults(func=cmd_promote)

    p = sub.add_parser("recurrence", help="violation counts per rule")
    p.add_argument("path")
    p.set_defaults(func=cmd_recurrence)

    p = sub.add_parser("sync-init", help="make the store a git repository")
    p.add_argument("path")
    p.add_argument("--remote", default=None)
    p.set_defaults(func=cmd_sync_init)

    p = sub.add_parser("sync-status", help="git sync state")
    p.add_argument("path")
    p.set_defaults(func=cmd_sync_status)

    p = sub.add_parser("sync-push", help="commit and push, with a secret scan")
    p.add_argument("path")
    p.add_argument("--message", "-m", default=None)
    p.set_defaults(func=cmd_sync_push)

    p = sub.add_parser("sync-pull", help="fetch and merge, keeping both sides")
    p.add_argument("path")
    p.set_defaults(func=cmd_sync_pull)

    p = sub.add_parser("sync-clone", help="clone a store from a remote")
    p.add_argument("remote")
    p.add_argument("path")
    p.set_defaults(func=cmd_sync_clone)

    p = sub.add_parser("agent-prompt", help="print the Indus agent instructions")
    p.add_argument("path")
    p.add_argument("--name", default="Memory Keeper")
    p.add_argument("--save", action="store_true", help="also write digest/AGENT.md")
    p.set_defaults(func=cmd_agent_prompt)

    p = sub.add_parser("bench", help="run the retrieval benchmark")
    p.add_argument("--k", type=int, default=5)
    p.add_argument("--verbose", "-v", action="store_true")
    p.set_defaults(func=cmd_bench)

    p = sub.add_parser("validate-install", help="check the store end to end")
    p.add_argument("path")
    p.add_argument("--no-probe", action="store_true")
    p.set_defaults(func=cmd_validate_install)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (StoreError, ValidationError) as exc:
        return _err(str(exc))
    except ConflictError as exc:
        return _err(str(exc))
    except NotFoundError as exc:
        return _err(str(exc))
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
