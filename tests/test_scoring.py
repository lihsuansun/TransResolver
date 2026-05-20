from app.services.scoring import Candidate, Query, score


def test_language_match_boosts_confidence():
    q = Query(title="挪威的森林", author="村上春樹", source_language="ja")
    same_lang = Candidate(title="ノルウェイの森", author="村上春樹", language="ja")
    diff_lang = Candidate(title="Norwegian Wood", author="Haruki Murakami", language="en")
    assert score(q, same_lang)[0] > score(q, diff_lang)[0]


def test_author_overlap_boosts_confidence():
    q = Query(title="挪威的森林", author="村上春樹", source_language="ja")
    match = Candidate(title="ノルウェイの森", author="村上春樹", language="ja")
    nomatch = Candidate(title="ノルウェイの森", author="無關作者", language="ja")
    c_match, ev = score(q, match)
    c_nomatch, _ = score(q, nomatch)
    assert c_match > c_nomatch
    assert ev["author_similarity"] == 1.0


def test_evidence_contains_signals_and_bounded_confidence():
    q = Query(title="x", author="a", source_language="en")
    c = Candidate(title="y", author="a", language="en")
    conf, ev = score(q, c)
    assert "language_match" in ev
    assert "author_similarity" in ev
    assert 0.0 <= conf <= 1.0


def test_cross_script_no_signal_is_honestly_low():
    # 中文 author vs romanized original author has ~0 string overlap, wrong language.
    # The engine must NOT fake a high score here — low confidence is the honest output.
    q = Query(title="檢查表", author="葛文德", source_language="en")
    c = Candidate(title="The Checklist Manifesto", author="Atul Gawande", language="ja")
    conf, _ = score(q, c)
    assert conf < 0.3


def test_search_rank_breaks_ties():
    q = Query(title="x", author="a", source_language="en")
    top = Candidate(title="y", author="z", language="ja", rank=0)
    deep = Candidate(title="y", author="z", language="ja", rank=9)
    assert score(q, top)[0] >= score(q, deep)[0]
