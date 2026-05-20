import pytest
from sqlmodel import select
from app.models import Work, Edition
from app.services import loader


def test_load_test_set_happy(session, tmp_path):
    csv_path = tmp_path / "test_set.csv"
    csv_path.write_text(
        "中文書名,中文作者,中文ISBN,原文書名,原文作者,原文ISBN,原文語言\n"
        "沼澤女孩,迪莉婭·歐文斯,9789861363926,Where the Crawdads Sing,Delia Owens,9780735219090,en\n",
        encoding="utf-8",
    )
    loader.load_test_set(session, str(csv_path))
    works = session.exec(select(Work)).all()
    editions = session.exec(select(Edition)).all()
    assert len(works) == 1
    assert len(editions) == 1
    assert editions[0].work_id == works[0].id


def test_load_test_set_dedupes_same_original(session, tmp_path):
    """檢查表 + 清單革命 share one original → one Work, two Editions.

    Proves the killer-case invariant holds on ingested data, not just the
    hand-built fixture.
    """
    csv_path = tmp_path / "test_set.csv"
    csv_path.write_text(
        "中文書名,中文作者,中文ISBN,原文書名,原文作者,原文ISBN,原文語言\n"
        "檢查表:不犯錯的祕密武器,葛文德,9789862165195,The Checklist Manifesto,Atul Gawande,9781429953382,en\n"
        "清單革命:不犯錯的祕密武器,葛文德,9789864795529,The Checklist Manifesto,Atul Gawande,9781429953382,en\n",
        encoding="utf-8",
    )
    loader.load_test_set(session, str(csv_path))
    works = session.exec(select(Work)).all()
    editions = session.exec(select(Edition)).all()
    assert len(works) == 1
    assert len(editions) == 2
    assert editions[0].work_id == editions[1].work_id == works[0].id


def test_load_test_set_missing_file(session, tmp_path):
    with pytest.raises(FileNotFoundError):
        loader.load_test_set(session, str(tmp_path / "does_not_exist.csv"))
