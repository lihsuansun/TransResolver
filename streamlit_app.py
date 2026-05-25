import os

import httpx
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000")

_LANG_LABEL = {
    "en": "英文", "ja": "日文", "fr": "法文",
    "de": "德文", "ko": "韓文", "es": "西班牙文",
}


def _lang(code: str | None) -> str:
    return _LANG_LABEL.get(code or "", code or "—")


_SOURCE_BADGE = {
    "db":           ("✅", "已確認", "green"),
    "pgvector":     ("🔍", "語意推測", "orange"),
    "openlibrary":  ("⚠️", "外部查詢", "orange"),
    "google_books": ("⚠️", "外部查詢", "orange"),
    "amazon_google":("⚠️", "外部查詢", "orange"),
    "booktw":       ("⚠️", "外部查詢", "orange"),
}

def _source_badge(result_source: str | None) -> None:
    if not result_source:
        return
    icon, label, color = _SOURCE_BADGE.get(result_source, ("❓", result_source, "gray"))
    st.markdown(
        f'<span style="background:{color};color:white;padding:2px 8px;'
        f'border-radius:4px;font-size:0.8em;">{icon} {label}</span>',
        unsafe_allow_html=True,
    )



def _cover_img(cover_url: str, amazon_url: str | None, width: int = 130) -> None:
    style = "border-radius:6px;box-shadow:0 2px 8px rgba(0,0,0,.18);"
    if amazon_url:
        st.markdown(
            f'<a href="{amazon_url}" target="_blank">'
            f'<img src="{cover_url}" width="{width}" style="{style}"/></a>',
            unsafe_allow_html=True,
        )
    else:
        st.image(cover_url, width=width)


def _original_card(data: dict) -> None:
    """Original work card: cover (if available) + title + author + ISBN + Amazon button."""
    cover_url = data.get("cover_url")
    amazon_url = data.get("amazon_url")

    if cover_url:
        col_img, col_info = st.columns([1, 3])
        with col_img:
            _cover_img(cover_url, amazon_url)
        with col_info:
            _original_text(data, amazon_url)
    else:
        _original_text(data, amazon_url)


def _original_text(data: dict, amazon_url: str | None) -> None:
    st.subheader(data.get("original_title") or "—")
    c1, c2 = st.columns(2)
    c1.write(f"**作者**：{data.get('original_author') or '—'}")
    c2.write(f"**語言**：{_lang(data.get('original_language'))}")
    if data.get("original_isbn"):
        st.caption(f"原文 ISBN：{data['original_isbn']}")
    if amazon_url:
        st.link_button("🛒 在 Amazon 查看原文", amazon_url)


def _edition_card(ed: dict) -> None:
    """Chinese edition card: title + author + ISBN + 博客來 button (no cover)."""
    st.subheader(ed.get("title") or "—")
    c1, c2 = st.columns(2)
    c1.write(f"**中文作者**：{ed.get('author') or '—'}")
    c2.write(f"**語言**：繁體中文")
    if ed.get("isbn"):
        st.caption(f"中文 ISBN：{ed['isbn']}")
    if ed.get("booktw_url"):
        st.link_button("📖 在博客來查看", ed["booktw_url"])


def _show_evidence(evidence: dict | None) -> None:
    if not evidence:
        return
    with st.expander("📊 評分依據（Evidence）"):
        if "language_match" in evidence:
            st.write(f"語言符合：{'✅' if evidence['language_match'] else '❌'}")
        if "author_similarity" in evidence:
            sim = evidence["author_similarity"]
            st.write(f"作者相似度：{sim:.0%}")
            st.progress(float(sim))
        if "search_rank" in evidence:
            st.write(f"搜尋排名：第 {evidence['search_rank'] + 1} 名")


def _show_rating(candidate_link_id: int | None) -> None:
    if not candidate_link_id:
        return
    st.write("這個結果正確嗎？")
    c1, c2 = st.columns(2)
    if c1.button("👍 正確", key=f"rate_good_{candidate_link_id}"):
        try:
            httpx.post(
                f"{API_URL}/rate",
                params={"candidate_link_id": candidate_link_id, "rating": 1},
                timeout=5.0,
            )
            st.success("謝謝回饋！")
        except httpx.HTTPError:
            st.warning("回饋傳送失敗")
    if c2.button("👎 錯誤", key=f"rate_bad_{candidate_link_id}"):
        try:
            httpx.post(
                f"{API_URL}/rate",
                params={"candidate_link_id": candidate_link_id, "rating": -1},
                timeout=5.0,
            )
            st.info("已記錄，感謝回饋。")
        except httpx.HTTPError:
            st.warning("回饋傳送失敗")


# ── Page layout ───────────────────────────────────────────────────────────────

st.set_page_config(page_title="中文書 ↔ 原文書查詢", page_icon="📚", layout="centered")
st.markdown(
    "<style>[data-testid='InputInstructions']{display:none!important}</style>",
    unsafe_allow_html=True,
)
st.title("📚 中文書 ↔ 原文書查詢")

with st.form("search_form"):
    col_title, col_author = st.columns([3, 2])
    title = col_title.text_input("書名", placeholder="中文或原文皆可：原子習慣 / Atomic Habits")
    author = col_author.text_input("作者（選填）", placeholder="中英文皆可")
    submitted = st.form_submit_button("查詢", type="primary", use_container_width=True)

if submitted and (title.strip() or author.strip()):
    try:
        r = httpx.get(
            f"{API_URL}/resolve",
            params={"title": title.strip(), "author": author.strip()},
            timeout=15.0,
        )
        r.raise_for_status()
        st.session_state.result = r.json()
    except httpx.HTTPError as exc:
        st.error(f"連線後端失敗：{exc}")
        st.session_state.result = None

data = st.session_state.get("result")
if data:
    status = data.get("status")

    if status == "no_match":
        st.warning("找不到對應的書籍。")

    elif status == "low_confidence":
        conf = data.get("confidence") or 0.0
        st.warning(f"找到可能的候選，但信心不足（{conf:.0%}），不確定是否正確。")
        st.write(f"**最佳候選書名**：{data.get('best_candidate')}")
        _show_evidence(data.get("evidence"))

    elif status == "resolved":
        zh_editions = data.get("zh_editions")

        # ── Reverse: original title / author → Chinese editions ───────────
        if zh_editions:
            count = len(zh_editions)
            st.success(f"找到 {count} 個繁體中文版本")
            _source_badge(data.get("result_source"))
            st.caption(
                f"原文：{data.get('original_title')} · {data.get('original_author') or ''}"
            )
            st.divider()
            for i, ed in enumerate(zh_editions):
                _edition_card(ed)
                if i < len(zh_editions) - 1:
                    st.divider()

        # ── Forward: Chinese title → original work ────────────────────────
        else:
            conf = data.get("confidence")
            label = f"（信心：{conf:.0%}）" if conf else ""
            st.success(f"找到原文書{label}")
            _source_badge(data.get("result_source"))
            _original_card(data)
            _show_evidence(data.get("evidence"))
            _show_rating(data.get("candidate_link_id"))
