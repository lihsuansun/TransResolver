from app.services import resolver


def test_resolve_exact_match(session, sample_works):
    result = resolver.resolve(session, "沼澤女孩")
    assert result is not None
    assert result.original_title == "Where the Crawdads Sing"


def test_resolve_partial_match(session, sample_works):
    # LIKE %沼澤% should still hit
    result = resolver.resolve(session, "沼澤")
    assert result is not None
    assert result.original_title == "Where the Crawdads Sing"


def test_resolve_no_match(session, sample_works):
    result = resolver.resolve(session, "完全不存在的書名")
    assert result is None


# === CRITICAL: killer cases — schema design correctness ===

def test_resolve_checklist_zh_v1(session, sample_works):
    """檢查表 → The Checklist Manifesto"""
    result = resolver.resolve(session, "檢查表")
    assert result is not None
    assert result.original_title == "The Checklist Manifesto"


def test_resolve_checklist_zh_v2(session, sample_works):
    """清單革命 → 同一個 The Checklist Manifesto (不同中文書名,同原文)"""
    result = resolver.resolve(session, "清單革命")
    assert result is not None
    assert result.original_title == "The Checklist Manifesto"


def test_resolve_checklist_both_versions_same_work(session, sample_works):
    """兩個中文版指向同一個 Work — 證明 Work↔Edition 一對多關聯設計正確。
    這個 test 是 schema 設計的 regression net,Sprint 3+ 升級 resolver 不能讓它壞掉。"""
    r1 = resolver.resolve(session, "檢查表")
    r2 = resolver.resolve(session, "清單革命")
    assert r1 is not None and r2 is not None
    assert r1.id == r2.id