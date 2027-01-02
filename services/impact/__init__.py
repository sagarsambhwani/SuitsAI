"""Multi-policy local document catalogue and LLM-free impact discovery (Layer 3)."""
from .catalogue import DEFAULT_DB_PATH, DocumentCatalogue
from .retrieval import METHODS, discover_clause_impacts, discover_policy_impacts, ensure_embeddings
from .viewer import build_impact_viewer

__all__ = [
    "DEFAULT_DB_PATH",
    "METHODS",
    "DocumentCatalogue",
    "build_impact_viewer",
    "discover_clause_impacts",
    "discover_policy_impacts",
    "ensure_embeddings",
]
