"""Reusable, LLM-free deterministic PDF reconstruction service.

Produces canonical structured JSON, derived hierarchical Markdown, structural
relationship graph, source evidence spans, quality report, warnings, and
unresolved regions. Zero generative LLM calls.
"""
from .engine import (
    DEFAULT_CACHE_DIR,
    DEFAULT_CONFIG,
    RECONSTRUCTION_VERSION,
    cache_identity,
    reconstruct_document,
    reconstruct_document_async,
)
from .viewer import build_viewer

__all__ = [
    "DEFAULT_CACHE_DIR",
    "DEFAULT_CONFIG",
    "RECONSTRUCTION_VERSION",
    "build_viewer",
    "cache_identity",
    "reconstruct_document",
    "reconstruct_document_async",
]
