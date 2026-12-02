from typing import Any, Literal

from pydantic import BaseModel


class ResolveResponse(BaseModel):
    status: Literal["resolved", "no_match"]
    # Original work info — present when status is "resolved"
    original_title: str | None = None
    original_author: str | None = None
    original_language: str | None = None
    original_isbn: str | None = None
    # Cover image and Amazon link when available
    cover_url: str | None = None
    amazon_url: str | None = None
    # Reverse-lookup results: list of zh-TW editions when querying by original title/author
    zh_editions: list[dict[str, Any]] | None = None
