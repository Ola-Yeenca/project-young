// Google Analytics, opt-in. Nothing loads from Google and no cookie is set until the visitor
// agrees (EU ePrivacy rules), and they can change their mind on the privacy page. Without
// NEXT_PUBLIC_GA_ID the whole thing is off and the banner never shows.

import { useSyncExternalStore } from "react";

export const GA_ID = process.env.NEXT_PUBLIC_GA_ID || "";

export type Choice = "yes" | "no" | null;

const KEY = "hoy-analytics";
const subs = new Set<() => void>();

function read(): Choice {
  try {
    const v = localStorage.getItem(KEY);
    return v === "yes" || v === "no" ? v : null;
  } catch {
    return null;
  }
}

export function chooseAnalytics(c: "yes" | "no") {
  try {
    localStorage.setItem(KEY, c);
  } catch {}
  subs.forEach((f) => f());
}

export function useAnalyticsChoice(): Choice | "unknown" {
  return useSyncExternalStore(
    (fn) => {
      subs.add(fn);
      window.addEventListener("storage", fn);
      return () => {
        subs.delete(fn);
        window.removeEventListener("storage", fn);
      };
    },
    read,
    () => "unknown",
  );
}

type GaWindow = Window & { dataLayer?: unknown[]; gtag?: (...a: unknown[]) => void } & Record<string, unknown>;

let loaded = false;

/** Load gtag.js once. Page views on client-side navigation come from GA4's enhanced measurement. */
export function startAnalytics() {
  const w = window as unknown as GaWindow;
  w[`ga-disable-${GA_ID}`] = false;
  if (loaded) return;
  loaded = true;
  w.dataLayer = w.dataLayer || [];
  // gtag.js reads the `arguments` objects themselves, so this can't be an arrow with rest args.
  w.gtag = function gtag() {
    // eslint-disable-next-line prefer-rest-params
    w.dataLayer!.push(arguments);
  };
  w.gtag("js", new Date());
  w.gtag("config", GA_ID);
  const s = document.createElement("script");
  s.async = true;
  s.src = `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(GA_ID)}`;
  document.head.appendChild(s);
}

/** Stop sending and remove GA's cookies (on this host and the registrable domain). */
export function stopAnalytics() {
  const w = window as unknown as GaWindow;
  w[`ga-disable-${GA_ID}`] = true;
  const host = location.hostname;
  const domains = ["", host, `.${host}`, `.${host.split(".").slice(-2).join(".")}`];
  for (const c of document.cookie.split(";")) {
    const name = c.split("=")[0].trim();
    if (name !== "_ga" && !name.startsWith("_ga_")) continue;
    for (const d of domains) document.cookie = `${name}=; Max-Age=0; path=/${d ? `; domain=${d}` : ""}`;
  }
}
