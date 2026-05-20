import json

import pytest
from sqlmodel import Session, select

from app.models import CandidateLink, Edition, Work


def test_unresolved_edition_has_no_work(session):
    ed = Edition(language="zh-TW", title="某本書", author="某作者")
    session.add(ed)
    session.commit()
    assert ed.work_id is None


def test_candidatelink_roundtrip(session):
    ed = Edition(language="zh-TW", title="沼澤女孩", author="迪莉婭·歐文斯", isbn="9789861363926")
    session.add(ed)
    session.flush()

    evidence = {"language_match": True, "author_similarity": 0.12, "search_rank": 0}
    link = CandidateLink(
        edition_id=ed.id,
        confidence=0.52,
        evidence_json=json.dumps(evidence),
        source="openlibrary",
        external_id="/works/OL17930368W",
        candidate_title="Where the Crawdads Sing",
        candidate_author="Delia Owens",
        candidate_language="en",
        candidate_year=2018,
        rank=0,
        is_best=True,
    )
    session.add(link)
    session.commit()

    stored = session.exec(select(CandidateLink).where(CandidateLink.edition_id == ed.id)).one()
    assert stored.confidence == pytest.approx(0.52)
    assert json.loads(stored.evidence_json)["language_match"] is True
    assert stored.is_best is True
    assert stored.candidate_title == "Where the Crawdads Sing"


def test_multiple_candidates_one_best(session):
    ed = Edition(language="zh-TW", title="檢查表", author="葛文德")
    session.add(ed)
    session.flush()

    links = [
        CandidateLink(
            edition_id=ed.id, confidence=0.72, evidence_json="{}",
            source="openlibrary", candidate_title="The Checklist Manifesto",
            candidate_author="Atul Gawande", rank=0, is_best=True,
        ),
        CandidateLink(
            edition_id=ed.id, confidence=0.31, evidence_json="{}",
            source="openlibrary", candidate_title="Checklist for Change",
            candidate_author="Robert Gerner", rank=1, is_best=False,
        ),
    ]
    session.add_all(links)
    session.commit()

    all_links = session.exec(
        select(CandidateLink).where(CandidateLink.edition_id == ed.id)
    ).all()
    assert len(all_links) == 2
    best = [lnk for lnk in all_links if lnk.is_best]
    assert len(best) == 1
    assert best[0].confidence > 0.5


def test_edition_relationship(session):
    ed = Edition(language="zh-TW", title="某書", author="某人")
    session.add(ed)
    session.flush()

    session.add(CandidateLink(
        edition_id=ed.id, confidence=0.4, evidence_json="{}",
        source="google_books", candidate_title="Some Book",
        candidate_author="Some Author",
    ))
    session.commit()
    session.refresh(ed)

    assert len(ed.candidate_links) == 1
    assert ed.candidate_links[0].source == "google_books"
