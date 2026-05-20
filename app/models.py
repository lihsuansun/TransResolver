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

    editions: list["Edition"] = Relationship(back_populates="work")


class Edition(SQLModel, table=True):
    """A specific published instance of a Work in a specific language/publisher.

    For this project, Editions are primarily the Traditional Chinese translations
    sold in the Taiwan market. Each Edition points to exactly one Work.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    zh_title: str = Field(index=True)  # indexed: resolver queries by this with LIKE
    zh_author: str
    zh_isbn: Optional[str] = None
    work_id: int = Field(foreign_key="work.id")

    work: Optional[Work] = Relationship(back_populates="editions")
