import os

import httpx
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(page_title="原文版本查詢", page_icon="📚")
st.title("📚 翻譯書 → 原文版本查詢")
st.caption("輸入中文書名，找出它翻譯自哪一本原文書")

title = st.text_input("中文書名", placeholder="例如：沼澤女孩 / 檢查表 / 清單革命")

if st.button("查詢", type="primary") and title.strip():
    try:
        r = httpx.get(
            f"{API_URL}/resolve", params={"title": title.strip()}, timeout=10.0
        )
        r.raise_for_status()
        data = r.json()
    except httpx.HTTPError as exc:
        st.error(f"連線後端失敗：{exc}")
    else:
        if data is None:
            st.warning("找不到對應的原文書。")
        else:
            st.success("找到原文書")
            st.metric("原文書名", data["original_title"])
            col1, col2 = st.columns(2)
            col1.write(f"**原文作者**：{data['original_author']}")
            col2.write(f"**原文語言**：{data['original_language']}")
            if data.get("original_isbn"):
                st.caption(f"原文 ISBN：{data['original_isbn']}")
