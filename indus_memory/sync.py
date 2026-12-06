"""GitHub sync: push and pull the store as a git repository.

Git is the right transport because it is the only durable, agent-writable store an
Indus connector exposes, and because it gives version history, diffs and rollback for
free. This module shells out to ``git``; it never talks to the GitHub API directly, so
the remote can be GitHub, a self-hosted server, or a bare repo on a USB stick.

Safety rules, all enforced here:

* A secret scan runs before every push. A credential found in a record blocks the push.
* Merge conflicts in JSONL are resolved by **keeping both sides** — a memory is never
  dropped to make a merge succeed.
* Conflicts in anything other than JSONL abort the merge, so nothing is resolved by
  guesswork.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .records import scan_secrets, utcnow

CONFLICT_MARKERS = ("<<<<<<<", "=======", ">>>>>>>", "|||||||")


class SyncError(Exception):
    """A sync operation failed and nothing was forced through."""


# ---------------------------------------------------------------------- git basics


def git_available() -> bool:
    """True when a ``git`` binary is on PATH."""
    return shutil.which("git") is not None


def _git(
    args: List[str],
    cwd: os.PathLike | str,
    check: bool = False,
    env: Optional[Dict[str, str]] = None,
) -> Tuple[int, str, str]:
    """Run a git command. Returns ``(returncode, stdout, stderr)``."""
    if not git_available():
        raise SyncError(
            "git is not installed or not on PATH; install git to use sync, "
            "or keep using local-only mode"
        )
    full_env = dict(os.environ)
    full_env.setdefault("GIT_TERMINAL_PROMPT", "0")   # never hang on a credential prompt
    if env:
        full_env.update(env)
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        env=full_env,
    )
    if check and proc.returncode != 0:
        raise SyncError(
            f"git {' '.join(args)} failed: {(proc.stderr or proc.stdout).strip()}"
        )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def is_repo(path: os.PathLike | str) -> bool:
    """True when the directory is the root of a git work tree."""
    target = Path(path)
    if not (target / ".git").exists():
        return False
    code, out, _ = _git(["rev-parse", "--is-inside-work-tree"], target)
    return code == 0 and out.strip() == "true"


# --------------------------------------------------------------------------- init


def init(
    store,
    remote: Optional[str] = None,
    branch: str = "main",
    commit_message: str = "init: indus-memory store",
) -> Dict[str, Any]:
    """Turn a store directory into a git repository with an initial commit."""
    root = store.root
    root.mkdir(parents=True, exist_ok=True)

    gitignore = root / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text(
            "export/\n*.zip\n*.tmp\n__pycache__/\n.DS_Store\n", encoding="utf-8"
        )

    fresh = not is_repo(root)
    if fresh:
        _git(["init"], root, check=True)
        # Use the requested branch name on old and new git alike.
        _git(["symbolic-ref", "HEAD", f"refs/heads/{branch}"], root)
    _ensure_identity(root)

    if remote:
        set_remote(store, remote)

    # The audit entry is written BEFORE the commit so the tree ends up clean.
    # Writing it afterwards left every store permanently "dirty", which then blocked
    # pull() — a self-inflicted bug worth the comment. It is skipped when nothing
    # changed, so re-running init does not create an empty commit every time.
    if fresh or remote:
        store._audit("sync.init", "git", note=remote or "local repo")

    _git(["add", "-A"], root, check=True)
    _, out, _ = _git(["status", "--porcelain"], root)
    committed = False
    if out.strip():
        _git(["commit", "-m", commit_message], root, check=True)
        committed = True

    return {"root": str(root), "branch": branch, "committed": committed, "remote": remote}


def _ensure_identity(root) -> None:
    """Make sure a commit can be made without touching the user's global config."""
    code, out, _ = _git(["config", "user.email"], root)
    if code != 0 or not out.strip():
        _git(["config", "user.email", "memory@localhost"], root, check=True)
        _git(["config", "user.name", "Indus Memory"], root, check=True)
    _git(["config", "commit.gpgsign", "false"], root)


def set_remote(store, url: str, name: str = "origin") -> None:
    code, out, _ = _git(["remote"], store.root)
    if name in out.split():
        _git(["remote", "set-url", name, url], store.root, check=True)
    else:
        _git(["remote", "add", name, url], store.root, check=True)


def remote_url(store) -> Optional[str]:
    if not is_repo(store.root):
        return None
    code, out, _ = _git(["remote", "get-url", "origin"], store.root)
    return out if code == 0 and out else None


# ------------------------------------------------------------------------- status


def status(store) -> Dict[str, Any]:
    """Repository state: branch, dirty flag, ahead/behind, remote."""
    if not is_repo(store.root):
        return {"repo": False, "dirty": False, "branch": None, "remote": None,
                "ahead": 0, "behind": 0}

    _, branch, _ = _git(["rev-parse", "--abbrev-ref", "HEAD"], store.root)
    _, porcelain, _ = _git(["status", "--porcelain"], store.root)
    remote = remote_url(store)

    ahead = behind = 0
    if remote:
        _git(["fetch", "--quiet", "origin"], store.root)
        code, counts, _ = _git(
            ["rev-list", "--left-right", "--count", f"origin/{branch}...HEAD"], store.root
        )
        if code == 0 and counts:
            parts = counts.split()
            if len(parts) == 2:
                behind, ahead = int(parts[0]), int(parts[1])

    return {
        "repo": True,
        "branch": branch,
        "dirty": bool(porcelain.strip()),
        "changed_files": len([l for l in porcelain.splitlines() if l.strip()]),
        "remote": remote,
        "ahead": ahead,
        "behind": behind,
    }


# ------------------------------------------------------------------- secret scan


def scan_store(store) -> List[Dict[str, str]]:
    """Scan every record for credential-like content. Returns findings."""
    findings: List[Dict[str, str]] = []
    for record in store.all_records():
        hits = scan_secrets(record.content) + scan_secrets(record.source.quote)
        if hits:
            findings.append({
                "id": record.id,
                "patterns": ", ".join(sorted(set(hits))),
            })
    return findings


# ---------------------------------------------------------------------- commit/push


def commit_all(store, message: Optional[str] = None) -> Dict[str, Any]:
    """Stage and commit everything. Returns whether a commit was made."""
    if not is_repo(store.root):
        raise SyncError("this store is not a git repository; run `sync init` first")

    _git(["add", "-A"], store.root, check=True)
    _, porcelain, _ = _git(["status", "--porcelain"], store.root)
    if not porcelain.strip():
        return {"committed": False, "files": 0}

    message = message or f"memory: sync {utcnow()}"
    _git(["commit", "-m", message], store.root, check=True)
    return {"committed": True, "files": len(porcelain.splitlines())}


def push(store, message: Optional[str] = None, force_scan: bool = True) -> Dict[str, Any]:
    """Commit, scan for secrets, then push. Refuses on a secret finding."""
    if not is_repo(store.root):
        raise SyncError("this store is not a git repository; run `sync init` first")
    if not remote_url(store):
        raise SyncError("no 'origin' remote configured; run `sync remote <url>`")

    if force_scan:
        findings = scan_store(store)
        if findings:
            details = "; ".join(f"{f['id']} ({f['patterns']})" for f in findings)
            raise SyncError(
                "push blocked: credential-like content found in "
                f"{len(findings)} record(s): {details}. "
                "Delete or rewrite those records, then push again."
            )

    _, branch, _ = _git(["rev-parse", "--abbrev-ref", "HEAD"], store.root)

    # Audit first, commit second: the entry travels in the commit it describes, and
    # the working tree is clean afterwards.
    store._audit("sync.push", branch, note="local commit prepared for push")
    commit = commit_all(store, message)

    code, out, err = _git(["push", "-u", "origin", branch], store.root)
    if code != 0:
        store._audit("sync.push_failed", branch, note=(err or out)[:200])
        raise SyncError(f"push failed: {err or out}")

    return {"pushed": True, "branch": branch, "committed": commit["committed"],
            "files": commit["files"]}


def pull(store, strategy: str = "union") -> Dict[str, Any]:
    """Fetch and merge from origin, resolving JSONL conflicts by keeping both sides.

    Anything that is not JSONL and conflicts aborts the merge, leaving the repository
    exactly as it was.
    """
    if not is_repo(store.root):
        raise SyncError("this store is not a git repository; run `sync init` first")
    if not remote_url(store):
        raise SyncError("no 'origin' remote configured")

    _, branch, _ = _git(["rev-parse", "--abbrev-ref", "HEAD"], store.root)
    _git(["fetch", "origin", branch], store.root, check=True)

    code, _, _ = _git(["rev-parse", "--verify", f"origin/{branch}"], store.root)
    if code != 0:
        return {"pulled": False, "reason": "remote branch does not exist yet"}

    if status(store).get("dirty"):
        raise SyncError("working tree has uncommitted changes; commit or discard first")

    code, out, err = _git(["merge", "--no-edit", f"origin/{branch}"], store.root)
    if code == 0:
        store._audit("sync.pull", branch, note="fast-forward or clean merge")
        commit_all(store, f"memory: pull {branch}")
        return {"pulled": True, "conflicts": [], "merged": out}

    conflicted = _conflicted_files(store)
    if not conflicted:
        raise SyncError(f"merge failed: {err or out}")

    non_jsonl = [f for f in conflicted if not f.endswith(".jsonl")]
    if non_jsonl:
        _git(["merge", "--abort"], store.root)
        raise SyncError(
            "merge aborted: conflicting files are not JSONL and cannot be merged "
            f"safely: {', '.join(non_jsonl)}. Resolve them by hand."
        )

    if strategy != "union":
        _git(["merge", "--abort"], store.root)
        raise SyncError(f"unknown conflict strategy {strategy!r}; only 'union' is supported")

    resolved = []
    for path in conflicted:
        _resolve_union(store.root / path)
        resolved.append(path)

    store._audit("sync.pull", branch, note=f"union-merged {len(resolved)} file(s)")
    _git(["add", "-A"], store.root, check=True)
    _git(["commit", "--no-edit"], store.root, check=True)
    return {"pulled": True, "conflicts": resolved, "strategy": "union"}


def _conflicted_files(store) -> List[str]:
    code, out, _ = _git(["diff", "--name-only", "--diff-filter=U"], store.root)
    return [line.strip() for line in out.splitlines() if line.strip()]


def _resolve_union(path: Path) -> None:
    """Keep every line from both sides of a JSONL conflict, de-duplicated."""
    if not path.exists():
        return
    lines = path.read_text(encoding="utf-8").splitlines()
    kept: List[str] = []
    seen: set = set()
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith(CONFLICT_MARKERS):
            continue
        if stripped in seen:
            continue
        try:
            json.loads(stripped)
        except json.JSONDecodeError:
            # A partial or corrupted line is not a memory; dropping it is safer than
            # writing something that will fail to parse on the next read.
            continue
        seen.add(stripped)
        kept.append(stripped)
    path.write_text("\n".join(kept) + ("\n" if kept else ""), encoding="utf-8")


# ----------------------------------------------------------------------- helpers


def clone(remote: str, destination: os.PathLike | str) -> Path:
    """Clone a store from a remote URL into ``destination``."""
    dest = Path(destination).expanduser().resolve()
    if dest.exists() and any(dest.iterdir()):
        raise SyncError(f"{dest} is not empty")
    dest.parent.mkdir(parents=True, exist_ok=True)
    code, out, err = _git(["clone", remote, str(dest)], dest.parent)
    if code != 0:
        raise SyncError(f"clone failed: {err or out}")
    return dest


def summary(store) -> str:
    """One-line status for CLI output."""
    state = status(store)
    if not state["repo"]:
        return "not a git repository (local-only mode)"
    parts = [f"branch {state['branch']}"]
    parts.append("dirty" if state["dirty"] else "clean")
    if state["remote"]:
        parts.append(f"ahead {state['ahead']}, behind {state['behind']}")
    else:
        parts.append("no remote")
    return " · ".join(parts)
