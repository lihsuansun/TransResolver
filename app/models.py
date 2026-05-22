from typing import Optional

from sqlmodel import Field, Relationship, SQLModel


class Work(SQLModel, table=True):
    """An abstract literary work — the 'original' book.

    One Work can have many Editions across different languages and publishers.
    e.g. Work='The Checklist Manifesto' → Editions=[檢查表, 清單革命].
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    original_title: str
    original_author: str
    original_language: str  # ISO-ish: "en", "ja", "fr", etc.
    original_isbn: Optional[str] = None  # public-domain books may have no canonical ISBN
    amazon_url: Optional[str] = None

    editions: list["Edition"] = Relationship(back_populates="work")


class Edition(SQLModel, table=True):
    """A specific published instance of a Work in a given language/market.

    Includes the Traditional Chinese translations sold in Taiwan, but the
    schema is language-neutral so any language edition can be stored.
    work_id is nullable: newly ingested zh-TW translations start unresolved.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    language: str = Field(index=True)  # "zh-TW", "en", "ja", "fr" ...
    title: str = Field(index=True)  # indexed: resolver queries by this with LIKE
    author: str
    isbn: Optional[str] = None
    source_language: Optional[str] = None  # hint from 作品語文(其他); ISO-ish "en","ja","fr"
    booktw_url: Optional[str] = None
    work_id: Optional[int] = Field(default=None, foreign_key="work.id")

    work: Optional[Work] = Relationship(back_populates="editions")
    candidate_links: list["CandidateLink"] = Relationship(back_populates="edition")


class CandidateLink(SQLModel, table=True):
    """One candidate original for an unresolved Edition, with confidence + evidence.

    The resolver stores top-N candidates per Edition. The best one above the
    confidence threshold gets promoted to link Edition→Work; the rest stay as
    an audit trail showing why the runner-ups were rejected.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    edition_id: int = Field(foreign_key="edition.id", index=True)
    confidence: float  # 0..1 blended score from scoring.py
    evidence_json: str  # JSON-encoded dict from scoring.score() evidence
    source: str  # "openlibrary" | "google_books"
    external_id: Optional[str] = None  # OL work key ("/works/OL…") or Google Books volume ID
    candidate_title: str
    candidate_author: str
    candidate_language: Optional[str] = None
    candidate_year: Optional[int] = None
    candidate_isbn: Optional[str] = None
    rank: Optional[int] = None  # search-result position; 0 = top hit
    is_best: bool = Field(default=False)  # True for the chosen candidate for this edition
    user_rating: Optional[int] = None  # 1 = correct, -1 = wrong, None = unrated

    edition: Optional[Edition] = Relationship(back_populates="candidate_links")
