"""Project memory: per-project state that survives between sessions.

A project is a directory under ``projects/<slug>/`` holding ``project.json`` (machine
readable) and ``log.md`` (human readable). It is deliberately a separate artefact from
the memory records: records answer "what did we decide", a project answers "where are
we now".
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .records import utcnow

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
MAX_DECISIONS = 50
MAX_ISSUES = 30
MAX_LOG = 100


class ProjectError(Exception):
    """A project operation failed."""


@dataclass
class Project:
    """The state of one ongoing project."""

    slug: str
    name: str = ""
    description: str = ""
    status: str = "active"          # active | paused | closed
    created_at: str = field(default_factory=utcnow)
    updated_at: str = field(default_factory=utcnow)
    stack: Dict[str, Any] = field(default_factory=dict)
    decisions: List[Dict[str, Any]] = field(default_factory=list)
    open_issues: List[str] = field(default_factory=list)
    progress_log: List[Dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not SLUG_RE.match(self.slug or ""):
            raise ProjectError(
                f"invalid project slug {self.slug!r}; use lowercase letters, digits and hyphens"
            )
        if not self.name:
            self.name = self.slug.replace("-", " ").title()

    # -- mutations -------------------------------------------------------

    def add_decision(
        self,
        decision: str,
        reason: str = "",
        rejected: str = "",
        adr: str = "",
    ) -> Dict[str, Any]:
        """Record a decision, including the alternative that was rejected."""
        entry = {
            "at": utcnow()[:10],
            "decision": decision.strip(),
            "reason": reason.strip(),
            "rejected": rejected.strip(),
            "adr": adr,
        }
        self.decisions.append(entry)
        if len(self.decisions) > MAX_DECISIONS:
            self.decisions = self.decisions[-MAX_DECISIONS:]
        self.touch()
        return entry

    def add_issue(self, issue: str) -> str:
        issue = issue.strip()
        if issue and issue not in self.open_issues:
            self.open_issues.append(issue)
            if len(self.open_issues) > MAX_ISSUES:
                self.open_issues = self.open_issues[-MAX_ISSUES:]
            self.touch()
        return issue

    def close_issue(self, issue: str) -> bool:
        for index, existing in enumerate(self.open_issues):
            if existing.lower() == issue.strip().lower():
                self.open_issues.pop(index)
                self.log(f"closed issue: {existing}")
                self.touch()
                return True
        return False

    def log(self, note: str) -> Dict[str, Any]:
        entry = {"at": utcnow(), "note": note.strip()}
        self.progress_log.append(entry)
        if len(self.progress_log) > MAX_LOG:
            self.progress_log = self.progress_log[-MAX_LOG:]
        return entry

    def touch(self) -> None:
        self.updated_at = utcnow()

    def close(self) -> None:
        self.status = "closed"
        self.touch()

    # -- serialisation ---------------------------------------------------

    def to_dict(self) -> Dict[str, Any]:
        return {
            "slug": self.slug,
            "name": self.name,
            "description": self.description,
            "status": self.status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "stack": self.stack,
            "decisions": self.decisions,
            "open_issues": self.open_issues,
            "progress_log": self.progress_log,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Read a project file, tolerating the shapes an agent may write by hand.

        Observed in a live install: ``key_decisions`` for ``decisions``,
        ``last_touched`` for ``updated_at``, and ``stack`` as a list rather than a
        dict. Reading these is better than silently showing an empty project.
        """
        stack = data.get("stack")
        if isinstance(stack, list):
            stack = {"languages": [str(item) for item in stack]}
        elif not isinstance(stack, dict):
            stack = {}

        decisions = data.get("decisions") or data.get("key_decisions") or []
        if not isinstance(decisions, list):
            decisions = []
        # Normalise each decision's date field so readers only handle one name.
        normalised = []
        for entry in decisions:
            if not isinstance(entry, dict):
                continue
            normalised.append({
                "at": entry.get("at") or entry.get("date") or "",
                "decision": entry.get("decision", ""),
                "reason": entry.get("reason", ""),
                "rejected": entry.get("rejected") or "",
                "adr": entry.get("adr", ""),
            })

        return cls(
            slug=data.get("slug", ""),
            name=data.get("name", ""),
            description=data.get("description", ""),
            status=str(data.get("status", "active")),
            created_at=data.get("created_at") or utcnow(),
            updated_at=data.get("updated_at") or data.get("last_touched") or utcnow(),
            stack=stack,
            decisions=normalised,
            open_issues=[str(i) for i in (data.get("open_issues") or [])],
            progress_log=list(data.get("progress_log") or []),
        )


# --------------------------------------------------------------------------- io


def project_path(store, slug: str):
    if not SLUG_RE.match(slug or ""):
        raise ProjectError(f"invalid project slug {slug!r}")
    return store.root / "projects" / slug / "project.json"


def load(store, slug: str) -> Project:
    """Load a project, raising if it does not exist."""
    path = project_path(store, slug)
    if not path.exists():
        raise ProjectError(f"no project named {slug!r}")
    with path.open("r", encoding="utf-8") as handle:
        return Project.from_dict(json.load(handle))


def exists(store, slug: str) -> bool:
    try:
        return project_path(store, slug).exists()
    except ProjectError:
        return False


def save(store, project: Project) -> Project:
    """Write the project atomically and mirror a human-readable log."""
    path = project_path(store, project.slug)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(project.to_dict(), indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    os.replace(tmp, path)

    # Keep the project's memory shard present so records have a home.
    shard = store.root / "memories" / "project" / f"{project.slug}.jsonl"
    shard.parent.mkdir(parents=True, exist_ok=True)
    shard.touch(exist_ok=True)

    _write_log(path.parent / "log.md", project)
    store._audit("project.saved", f"project:{project.slug}", note=project.status)
    return project


def _write_log(path, project: Project) -> None:
    lines = [f"# {project.name}", "", f"_{project.description}_" if project.description else "",
             "", f"Status: **{project.status}** · last touched {project.updated_at}", ""]
    if project.open_issues:
        lines += ["## Open issues", ""]
        lines += [f"- [ ] {issue}" for issue in project.open_issues]
        lines.append("")
    if project.decisions:
        lines += ["## Decisions", ""]
        for decision in project.decisions[-10:]:
            text = f"- **{decision.get('at', '')}** {decision.get('decision', '')}"
            if decision.get("rejected"):
                text += f" — rejected: {decision['rejected']}"
            lines.append(text)
        lines.append("")
    if project.progress_log:
        lines += ["## Log", ""]
        for entry in project.progress_log[-20:]:
            lines.append(f"- {entry.get('at', '')[:10]} — {entry.get('note', '')}")
        lines.append("")
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def ensure(store, slug: str, name: str = "", description: str = "") -> Project:
    """Load a project, creating it if it does not exist."""
    if exists(store, slug):
        return load(store, slug)
    project = Project(slug=slug, name=name or "", description=description)
    return save(store, project)


def update_project(
    store,
    slug: str,
    description: Optional[str] = None,
    name: Optional[str] = None,
    status: Optional[str] = None,
) -> Project:
    """Change a project's descriptive fields without touching its history.

    The description is what a reader sees first in the digest, so a stale one
    contradicts the decisions underneath it.
    """
    project = load(store, slug)
    if description is not None:
        project.description = description.strip()
    if name is not None:
        project.name = name.strip()
    if status is not None:
        project.status = status.strip()
    project.touch()
    return save(store, project)


def list_projects(store, include_closed: bool = False) -> List[Project]:
    """All projects, most recently touched first."""
    root = store.root / "projects"
    projects: List[Project] = []
    if not root.exists():
        return projects
    for path in sorted(root.glob("*/project.json")):
        try:
            with path.open("r", encoding="utf-8") as handle:
                project = Project.from_dict(json.load(handle))
        except (json.JSONDecodeError, OSError, ProjectError):
            continue
        if project.status == "closed" and not include_closed:
            continue
        projects.append(project)
    projects.sort(key=lambda p: p.updated_at, reverse=True)
    return projects


def active_slugs(store) -> List[str]:
    return [project.slug for project in list_projects(store)]


def summary(project: Project) -> str:
    """One-line summary for CLI output."""
    issues = f"{len(project.open_issues)} open" if project.open_issues else "no open issues"
    return f"{project.slug:<22} {project.status:<7} {project.updated_at[:10]}  {issues}"
