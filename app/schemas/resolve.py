from typing import Any, Literal

from pydantic import BaseModel


class ResolveResponse(BaseModel):
    status: Literal["resolved", "low_confidence", "no_match"]
    # Original work info — present when status is "resolved"
    original_title: str | None = None
    original_author: str | None = None
    original_language: str | None = None
    original_isbn: str | None = None
    # Confidence + evidence — present whenever there was a best candidate
    confidence: float | None = None
    evidence: dict[str, Any] | None = None
    # Best candidate title even when not resolved (for "low_confidence" transparency)
    best_candidate: str | None = None
    # Enrichment — cover image and Amazon link when available
    cover_url: str | None = None
    amazon_url: str | None = None
    # DB IDs for the /rate endpoint — present only when the result was persisted
    candidate_link_id: int | None = None
    # Reverse-lookup results: list of zh-TW editions when querying by original title/author
    zh_editions: list[dict[str, Any]] | None = None
    # Result provenance: "db" | "pgvector" | "google_books" | "openlibrary" | "amazon_google" | "booktw"
    result_source: str | None = None
