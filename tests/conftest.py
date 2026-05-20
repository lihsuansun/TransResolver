import pytest
from sqlmodel import SQLModel, Session, create_engine
from app.models import Work, Edition, CandidateLink


@pytest.fixture
def session():
    """Fresh in-memory SQLite DB per test. Isolated, fast."""
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


@pytest.fixture
def sample_works(session):
    """Seed: Where the Crawdads Sing + The Checklist Manifesto (with 2 zh editions)."""
    crawdads = Work(
        original_title="Where the Crawdads Sing",
        original_author="Delia Owens",
        original_language="en",
        original_isbn="9780735219090",
    )
    checklist = Work(
        original_title="The Checklist Manifesto",
        original_author="Atul Gawande",
        original_language="en",
        original_isbn="9781429953382",
    )
    session.add_all([crawdads, checklist])
    session.flush()  # need IDs

    session.add_all([
        Edition(language="zh-TW", title="沼澤女孩", author="迪莉婭·歐文斯",
                isbn="9789861363926", work_id=crawdads.id),
        Edition(language="zh-TW", title="檢查表:不犯錯的祕密武器", author="葛文德",
                isbn="9789862165195", work_id=checklist.id),
        Edition(language="zh-TW", title="清單革命:不犯錯的祕密武器", author="葛文德",
                isbn="9789864795529", work_id=checklist.id),
    ])
    session.commit()
    return {"crawdads": crawdads, "checklist": checklist}