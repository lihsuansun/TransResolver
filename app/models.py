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
    booktw_url: Optional[str] = None
    work_id: Optional[int] = Field(default=None, foreign_key="work.id")

    work: Optional[Work] = Relationship(back_populates="editions")
