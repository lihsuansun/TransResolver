// Typed client for the FastAPI backend. These types mirror
// app/schemas/resolve.py::ResolveResponse; keep them in sync.

export interface ZhEdition {
  title?: string | null;
  author?: string | null;
  isbn?: string | null;
  booktw_url?: string | null;
}

export interface Evidence {
  language_match?: boolean;
  author_similarity?: number;
  search_rank?: number;
}

export interface ResolveResponse {
  status: "resolved" | "low_confidence" | "no_match";
  original_title?: string | null;
  original_author?: string | null;
  original_language?: string | null;
  original_isbn?: string | null;
  confidence?: number | null;
  evidence?: Evidence | null;
  best_candidate?: string | null;
  cover_url?: string | null;
  amazon_url?: string | null;
  candidate_link_id?: number | null;
  zh_editions?: ZhEdition[] | null;
}

const API_URL = (import.meta.env.VITE_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

// Render's free tier sleeps; a cold start can take ~60s. Wait long enough
// for the API to wake instead of failing fast.
const REQUEST_TIMEOUT_MS = 90_000;

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    const res = await fetch(`${API_URL}${path}`, { ...init, signal: controller.signal });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return (await res.json()) as T;
  } finally {
    clearTimeout(timer);
  }
}

export function resolve(title: string, author: string): Promise<ResolveResponse> {
  const qs = new URLSearchParams({ title, author });
  return request<ResolveResponse>(`/resolve?${qs}`);
}

export function rate(candidateLinkId: number, rating: 1 | -1): Promise<unknown> {
  const qs = new URLSearchParams({
    candidate_link_id: String(candidateLinkId),
    rating: String(rating),
  });
  return request(`/rate?${qs}`, { method: "POST" });
}
