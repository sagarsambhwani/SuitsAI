"""Multi-policy local document catalogue and LLM-free impact discovery (Layer 3)."""
from .catalogue import DEFAULT_DB_PATH, DocumentCatalogue
from .hierarchical import (
    HIER_METHODS,
    build_evidence_package,
    discover_hierarchical,
    expand_structural_context,
    stage1_policy_discovery,
)
from .retrieval import METHODS, discover_clause_impacts, discover_policy_impacts, ensure_embeddings
from .viewer import build_impact_viewer

__all__ = [
    "DEFAULT_DB_PATH",
    "HIER_METHODS",
    "METHODS",
    "DocumentCatalogue",
    "build_evidence_package",
    "build_impact_viewer",
    "discover_clause_impacts",
    "discover_hierarchical",
    "discover_policy_impacts",
    "ensure_embeddings",
    "expand_structural_context",
    "stage1_policy_discovery",
]
