import os

import httpx
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000")


def _show_evidence(evidence: dict | None) -> None:
    if not evidence:
        return
    with st.expander("📊 評分依據（Evidence）"):
        if "language_match" in evidence:
            matched = evidence["language_match"]
            st.write(f"語言符合：{'✅' if matched else '❌'}")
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


st.set_page_config(page_title="原文版本查詢", page_icon="📚")
st.title("📚 翻譯書 → 原文版本查詢")
st.caption("輸入中文書名，找出它翻譯自哪一本原文書")

col_title, col_author = st.columns([2, 1])
title = col_title.text_input("中文書名", placeholder="例如：沼澤女孩 / 挪威的森林")
author = col_author.text_input("中文作者（選填）", placeholder="例如：村上春樹")

if st.button("查詢", type="primary") and title.strip():
    try:
        r = httpx.get(
            f"{API_URL}/resolve",
            params={"title": title.strip(), "author": author.strip()},
            timeout=15.0,
        )
        r.raise_for_status()
        data = r.json()
    except httpx.HTTPError as exc:
        st.error(f"連線後端失敗：{exc}")
    else:
        status = data.get("status")

        if status == "no_match":
            st.warning("找不到對應的原文書。（OpenLibrary 無結果，或信心分數過低）")

        elif status == "low_confidence":
            conf = data.get("confidence") or 0.0
            st.warning(f"找到可能的候選，但信心不足（{conf:.0%}），不確定是否正確。")
            st.write(f"**最佳候選書名**：{data.get('best_candidate')}")
            _show_evidence(data.get("evidence"))

        elif status == "resolved":
            conf = data.get("confidence")
            st.success("✅ 找到原文書" + (f"（信心：{conf:.0%}）" if conf else ""))

            cover_url = data.get("cover_url")
            amazon_url = data.get("amazon_url")
            if cover_url:
                col_img, col_info = st.columns([1, 3])
                with col_img:
                    if amazon_url:
                        st.markdown(
                            f'<a href="{amazon_url}" target="_blank">'
                            f'<img src="{cover_url}" width="120"/></a>',
                            unsafe_allow_html=True,
                        )
                    else:
                        st.image(cover_url, width=120)
                with col_info:
                    st.metric("原文書名", data["original_title"])
                    c1, c2 = st.columns(2)
                    c1.write(f"**原文作者**：{data.get('original_author') or '—'}")
                    c2.write(f"**原文語言**：{data.get('original_language') or '—'}")
                    if data.get("original_isbn"):
                        st.caption(f"原文 ISBN：{data['original_isbn']}")
            else:
                st.metric("原文書名", data["original_title"])
                c1, c2 = st.columns(2)
                c1.write(f"**原文作者**：{data.get('original_author') or '—'}")
                c2.write(f"**原文語言**：{data.get('original_language') or '—'}")
                if data.get("original_isbn"):
                    st.caption(f"原文 ISBN：{data['original_isbn']}")
                if amazon_url:
                    st.markdown(f"[在 Amazon 查看原文書]({amazon_url})")

            _show_evidence(data.get("evidence"))
            _show_rating(data.get("candidate_link_id"))
