import type { Album, City, CityBundle, EventItem, FAQ, Global, Product, Site, Talent, Track } from "./types";

/**
 * The API base. On the server we call the Django API's public URL; in the browser we call our own
 * origin and next.config rewrites /api/v1/* to the API, so no CORS is needed.
 *
 * Not API_PROXY_URL for server fetches: that private address is plain HTTP, and Django's
 * SECURE_SSL_REDIRECT answers a request without X-Forwarded-Proto: https with a 301 to https on a
 * port that doesn't speak TLS, so every server render hung (Dec 2026). The rewrites can use it
 * because they forward the visitor's X-Forwarded-Proto. Server reads are cached ("use cache"), so a
 * private hop would save almost nothing anyway.
 */
const PUBLIC_API = (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8017/api/v1").replace(/\/$/, "");
export const SERVER_API = PUBLIC_API;
export const base = () => (typeof window === "undefined" ? SERVER_API : "/api/v1");

const PUBLIC_ORIGIN = new URL(PUBLIC_API).origin;
const SERVER_ORIGIN = new URL(SERVER_API).origin;
const INTERNAL_MEDIA_PREFIX = SERVER_ORIGIN !== PUBLIC_ORIGIN ? `${SERVER_ORIGIN}/media/` : "";

/** Rewrites any media URL Django built against a private server origin back to the public origin. */
function rewriteInternalMedia<T>(value: T): T {
  if (!INTERNAL_MEDIA_PREFIX) return value;
  if (typeof value === "string") {
    return (value.startsWith(INTERNAL_MEDIA_PREFIX) ? PUBLIC_ORIGIN + value.slice(SERVER_ORIGIN.length) : value) as T;
  }
  if (Array.isArray(value)) return value.map(rewriteInternalMedia) as T;
  if (value && typeof value === "object") {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(value)) out[k] = rewriteInternalMedia(v);
    return out as T;
  }
  return value;
}

/**
 * Media for canvas drawing (the record label reads pixels for its grain). URLs on the API's own
 * origin go through our /media rewrite, so the browser sees them as same-origin and needs no CORS.
 * Other origins (R2/CDN) are returned unchanged: those buckets need a CORS rule for the site.
 */
export const mediaSrc = (url: string | null | undefined) =>
  url && typeof window !== "undefined" && url.startsWith(PUBLIC_ORIGIN + "/media/") ? url.slice(PUBLIC_ORIGIN.length) : url ?? null;

type Page<T> = { results: T[]; next: string | null };

export async function get<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(base() + path, { headers: { Accept: "application/json" }, ...init });
  if (!res.ok) throw new Error(`GET ${path} failed (${res.status})`);
  const data = (await res.json()) as T;
  return typeof window === "undefined" ? rewriteInternalMedia(data) : data;
}

/** Reads a list, following DRF page links. Unpaginated endpoints return a plain array. */
export async function list<T>(path: string): Promise<T[]> {
  const first = await get<T[] | Page<T>>(path);
  if (Array.isArray(first)) return first;
  let items = first.results;
  let next = first.next;
  while (next) {
    const u = new URL(next);
    const page = await get<Page<T>>(u.pathname.replace(/^.*\/api\/v1/, "") + u.search);
    items = items.concat(page.results);
    next = page.next;
  }
  return items;
}

const safe = async <T>(p: Promise<T>, fallback: T): Promise<T> => {
  try {
    return await p;
  } catch {
    return fallback;
  }
};

export async function loadGlobal(): Promise<Global> {
  try {
    return await get<Global>("/global/");
  } catch {
    const [cities, site, faqs, radio] = await Promise.all([
      safe(list<City>("/cities/"), []),
      safe(get<Site>("/site/"), null),
      safe(list<FAQ>("/faqs/"), []),
      safe(list<Track>("/radio/"), []),
    ]);
    return { cities, site, faqs, radio };
  }
}

export async function loadCity(city: string): Promise<CityBundle> {
  try {
    return await get<CityBundle>(`/cities/${encodeURIComponent(city)}/bundle/`);
  } catch {
    const q = `?city=${encodeURIComponent(city)}`;
    const [featured, events, past, talent, albums, products] = await Promise.all([
      safe(list<EventItem>(`/events/${q}&featured=1`), []),
      safe(list<EventItem>(`/events/${q}`), []),
      safe(list<EventItem>(`/events/${q}&when=past`), []),
      safe(list<Talent>(`/talent/${q}`), []),
      safe(list<Album>(`/gallery/${q}&include=items`), []),
      safe(list<Product>(`/products/${q}`), []),
    ]);
    const full = await Promise.all(
      albums.map((a) => (Array.isArray(a.items) ? Promise.resolve(a) : safe(get<Album>(`/gallery/${a.slug}/`), { ...a, items: [] }))),
    );
    return { city, featured, events, past, talent, albums: full, products };
  }
}

export type Sent = { ok: true; reference: string } | { ok: false; status: number; errors: Record<string, string> };

/** POSTs an enquiry. 400 → field errors, 429 → throttled, anything else → a general error. */
export async function post(path: string, body: Record<string, unknown>): Promise<Sent> {
  try {
    const res = await fetch(base() + path, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (res.ok) return { ok: true, reference: data.reference };
    const errors: Record<string, string> = {};
    if (res.status === 400 && data && typeof data === "object") {
      for (const [k, v] of Object.entries(data)) errors[k === "non_field_errors" || k === "detail" ? "__all__" : k] = Array.isArray(v) ? String(v[0]) : String(v);
    } else if (res.status === 429) {
      errors.__all__ = "Too many messages. Please try again later.";
    } else {
      errors.__all__ = "Something went wrong. Please try again.";
    }
    return { ok: false, status: res.status, errors };
  } catch {
    return { ok: false, status: 0, errors: { __all__: "Something went wrong. Please try again." } };
  }
}
