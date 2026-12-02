import { rate, resolve, type Evidence, type ResolveResponse, type ZhEdition } from "./api";

const LANG_LABEL: Record<string, string> = {
  en: "英文", ja: "日文", fr: "法文", de: "德文", ko: "韓文", es: "西班牙文",
};
const lang = (code?: string | null) => (code ? LANG_LABEL[code] ?? code : "—");
const pct = (n: number) => `${Math.round(n * 100)}%`;

const form = document.querySelector<HTMLFormElement>("#search-form")!;
const statusEl = document.querySelector<HTMLParagraphElement>("#status")!;
const resultEl = document.querySelector<HTMLElement>("#result")!;

// ── DOM helpers ─────────────────────────────────────────────────────────────
// All API text goes through textContent, never innerHTML, so book data
// can't inject markup.

function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  props: { class?: string; text?: string } = {},
  ...children: (Node | null)[]
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (props.class) node.className = props.class;
  if (props.text !== undefined) node.textContent = props.text;
  for (const c of children) if (c) node.append(c);
  return node;
}

function safeUrl(url?: string | null): string | null {
  if (!url) return null;
  try {
    const u = new URL(url);
    return u.protocol === "https:" || u.protocol === "http:" ? u.href : null;
  } catch {
    return null;
  }
}

function linkButton(label: string, url?: string | null): HTMLAnchorElement | null {
  const href = safeUrl(url);
  if (!href) return null;
  const a = el("a", { class: "button secondary", text: label });
  a.href = href;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}

function field(label: string, value: string): HTMLParagraphElement {
  return el("p", {}, el("strong", { text: `${label}：` }), document.createTextNode(value));
}

function banner(kind: "success" | "warning", text: string): HTMLDivElement {
  return el("div", { class: `banner ${kind}`, text });
}

function setStatus(text: string | null) {
  statusEl.hidden = text === null;
  statusEl.textContent = text ?? "";
}

// ── Cards ───────────────────────────────────────────────────────────────────

function originalCard(d: ResolveResponse): HTMLElement {
  const info = el(
    "div",
    { class: "info" },
    el("h2", { text: d.original_title || "—" }),
    field("作者", d.original_author || "—"),
    field("語言", lang(d.original_language)),
    d.original_isbn ? el("p", { class: "caption", text: `原文 ISBN：${d.original_isbn}` }) : null,
    linkButton("🛒 在 Amazon 查看原文", d.amazon_url),
  );

  const cover = safeUrl(d.cover_url);
  if (!cover) return el("article", { class: "card" }, info);

  const img = el("img", { class: "cover" });
  img.src = cover;
  img.alt = d.original_title ?? "封面";
  img.loading = "lazy";
  return el("article", { class: "card with-cover" }, img, info);
}

function editionCard(ed: ZhEdition): HTMLElement {
  return el(
    "article",
    { class: "card" },
    el(
      "div",
      { class: "info" },
      el("h2", { text: ed.title || "—" }),
      field("中文作者", ed.author || "—"),
      field("語言", "繁體中文"),
      ed.isbn ? el("p", { class: "caption", text: `中文 ISBN：${ed.isbn}` }) : null,
      linkButton("📖 在博客來查看", ed.booktw_url),
    ),
  );
}

function evidenceBlock(ev?: Evidence | null): HTMLElement | null {
  if (!ev) return null;
  const details = el("details", {}, el("summary", { text: "📊 評分依據（Evidence）" }));
  if (ev.language_match !== undefined) {
    details.append(field("語言符合", ev.language_match ? "✅" : "❌"));
  }
  if (ev.author_similarity !== undefined) {
    const bar = el("progress");
    bar.max = 1;
    bar.value = ev.author_similarity;
    details.append(field("作者相似度", pct(ev.author_similarity)), bar);
  }
  if (ev.search_rank !== undefined) {
    details.append(field("搜尋排名", `第 ${ev.search_rank + 1} 名`));
  }
  return details;
}

function ratingBlock(id?: number | null): HTMLElement | null {
  if (!id) return null;
  const msg = el("p", { class: "caption" });
  const good = el("button", { class: "secondary", text: "👍 正確" });
  const bad = el("button", { class: "secondary", text: "👎 錯誤" });

  const send = async (value: 1 | -1) => {
    good.disabled = bad.disabled = true;
    try {
      await rate(id, value);
      msg.textContent = value === 1 ? "謝謝回饋！" : "已記錄，感謝回饋。";
    } catch {
      msg.textContent = "回饋傳送失敗";
      good.disabled = bad.disabled = false;
    }
  };
  good.addEventListener("click", () => send(1));
  bad.addEventListener("click", () => send(-1));

  return el("div", { class: "rating" }, el("p", { text: "這個結果正確嗎？" }),
    el("div", { class: "row" }, good, bad), msg);
}

// ── Render a /resolve response ──────────────────────────────────────────────

function render(d: ResolveResponse) {
  resultEl.replaceChildren();

  if (d.status === "no_match") {
    resultEl.append(banner("warning", "找不到對應的書籍。"));
    return;
  }

  if (d.status === "low_confidence") {
    resultEl.append(
      banner("warning", `找到可能的候選，但信心不足（${pct(d.confidence ?? 0)}），不確定是否正確。`),
      field("最佳候選書名", d.best_candidate || "—"),
    );
    const ev = evidenceBlock(d.evidence);
    if (ev) resultEl.append(ev);
    return;
  }

  // Reverse lookup: original title/author → zh-TW editions
  if (d.zh_editions?.length) {
    resultEl.append(
      banner("success", `找到 ${d.zh_editions.length} 個繁體中文版本`),
      el("p", { class: "caption", text: `原文：${d.original_title ?? ""} · ${d.original_author ?? ""}` }),
      ...d.zh_editions.map(editionCard),
    );
    return;
  }

  // Forward lookup: Chinese title → original work
  const conf = d.confidence ? `（信心：${pct(d.confidence)}）` : "";
  resultEl.append(banner("success", `✅ 找到原文書${conf}`), originalCard(d));
  for (const block of [evidenceBlock(d.evidence), ratingBlock(d.candidate_link_id)]) {
    if (block) resultEl.append(block);
  }
}

// ── Search ──────────────────────────────────────────────────────────────────

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const data = new FormData(form);
  const title = String(data.get("title") ?? "").trim();
  const author = String(data.get("author") ?? "").trim();
  if (!title && !author) return;

  const button = form.querySelector("button")!;
  button.disabled = true;
  resultEl.replaceChildren();
  setStatus("查詢中…");
  // If the API is cold-starting, tell the user why it's slow.
  const wakeHint = setTimeout(() => setStatus("伺服器喚醒中，第一次查詢約需 30–60 秒…"), 4000);

  try {
    render(await resolve(title, author));
    setStatus(null);
  } catch (err) {
    setStatus(null);
    resultEl.replaceChildren(banner("warning", `連線後端失敗：${(err as Error).message}`));
  } finally {
    clearTimeout(wakeHint);
    button.disabled = false;
  }
});
