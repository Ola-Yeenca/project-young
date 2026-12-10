// Event views and Buy clicks for the Studio Tickets page. Counts only: no cookie and no identifier is
// sent or kept (sessionStorage remembers just that this tab already counted an event), so this isn't
// gated by the analytics consent prompt.

import { base } from "./api";

const url = (slug: string, what: "seen" | "buy") => `${base()}/events/${encodeURIComponent(slug)}/${what}/`;

/** Storage can be blocked; then this page load remembers instead. */
const counted = new Set<string>();

const firstTime = (slug: string) => {
  const key = `hoy:seen:${slug}`;
  if (counted.has(key)) return false;
  counted.add(key);
  try {
    if (sessionStorage.getItem(key)) return false;
    sessionStorage.setItem(key, "1");
  } catch {}
  return true;
};

/** This visitor saw the event somewhere on the site: counted at most once per tab session. */
export function trackView(slug: string) {
  if (!slug || !firstTime(slug)) return;
  fetch(url(slug, "seen"), { method: "POST", keepalive: true }).catch(() => {});
}

/** A Buy link was clicked. Fire and forget: never blocks or delays the navigation. */
export function trackBuy(slug: string) {
  if (!slug) return;
  try {
    if (navigator.sendBeacon?.(url(slug, "buy"))) return;
    fetch(url(slug, "buy"), { method: "POST", keepalive: true }).catch(() => {});
  } catch {}
}
