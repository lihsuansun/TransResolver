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
        st.warning("這本書還沒收錄。")

    elif status == "resolved":
        zh_editions = data.get("zh_editions")

        # ── Reverse: original title / author → Chinese editions ───────────
        if zh_editions:
            count = len(zh_editions)
            st.success(f"找到 {count} 個繁體中文版本")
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
            st.success("✅ 找到原文書")
            _original_card(data)
