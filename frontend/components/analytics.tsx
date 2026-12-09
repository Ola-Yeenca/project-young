"use client";

// The analytics question, asked once, and the switch for the privacy page. See lib/analytics.ts.

import Link from "next/link";
import { useEffect } from "react";
import { GA_ID, chooseAnalytics, startAnalytics, stopAnalytics, useAnalyticsChoice } from "@/lib/analytics";

export function Analytics() {
  const c = useAnalyticsChoice();
  useEffect(() => {
    if (!GA_ID) return;
    if (c === "yes") startAnalytics();
    else if (c === "no") stopAnalytics();
  }, [c]);
  if (!GA_ID || c !== null) return null;
  return (
    <div className="consent" role="region" aria-label="Analytics cookies">
      <p>
        Can we use Google Analytics cookies to see how the site is used? <Link href="/privacy#cookies">Learn more</Link>
      </p>
      <button className="on" onClick={() => chooseAnalytics("yes")}>
        Allow
      </button>
      <button onClick={() => chooseAnalytics("no")}>No</button>
    </div>
  );
}

/** For the privacy page: the visitor's current choice, switchable. */
export function AnalyticsSetting() {
  const c = useAnalyticsChoice();
  if (!GA_ID || c === "unknown") return null;
  const on = c === "yes";
  return (
    <label className="toggle">
      <input type="checkbox" checked={on} onChange={() => chooseAnalytics(on ? "no" : "yes")} />
      <span>Allow Google Analytics cookies</span>
    </label>
  );
}
