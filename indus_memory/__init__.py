"""Indus Memory — persistent, auditable memory for Indus.

Phase 2: local store. Standard library only, no dependencies.

Public API::

    from indus_memory import Store, MemoryRecord
    store = Store.init("~/.indus-memory")
    store.add(MemoryRecord(...))
    store.search("billing database")
"""

from .records import (
    Approval,
    MemoryRecord,
    RuleProposal,
    Source,
    Validity,
    ValidationError,
    compute_hash,
    new_id,
    scan_secrets,
    utcnow,
)
from .store import ConflictError, NotFoundError, Store, StoreError

__version__ = "1.0.6"

__all__ = [
    "Store",
    "MemoryRecord",
    "RuleProposal",
    "Source",
    "Validity",
    "Approval",
    "ValidationError",
    "StoreError",
    "NotFoundError",
    "ConflictError",
    "compute_hash",
    "new_id",
    "scan_secrets",
    "utcnow",
    "__version__",
]
