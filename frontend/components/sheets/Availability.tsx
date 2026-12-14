"use client";

// Three-month strip on the talent sheet: this month and the next two. Booked days are struck
// through and dimmed (never red); each day is text with its own label, so it reads without colour.

import { useState } from "react";
import { pad } from "@/lib/format";

const WEEKDAYS = ["M", "T", "W", "T", "F", "S", "S"];
const key = (y: number, m: number, d: number) => `${y}-${pad(m + 1)}-${pad(d)}`;

type Month = { y: number; m: number; label: string; offset: number; days: number };

function monthsFrom(today: Date, count: number): Month[] {
  return Array.from({ length: count }, (_, i) => {
    const first = new Date(today.getFullYear(), today.getMonth() + i, 1);
    const y = first.getFullYear(),
      m = first.getMonth();
    return {
      y,
      m,
      label: first.toLocaleDateString("en-GB", { month: "long", year: "numeric" }),
      offset: (first.getDay() + 6) % 7, // Monday first
      days: new Date(y, m + 1, 0).getDate(),
    };
  });
}

export function Availability({ unavailable, style }: { unavailable: string[]; style?: React.CSSProperties }) {
  // Read the clock once, on the client (the sheet body only renders after the profile loads).
  const [today] = useState(() => new Date());
  const taken = new Set(unavailable);
  const todayKey = key(today.getFullYear(), today.getMonth(), today.getDate());
  const months = monthsFrom(today, 3);

  return (
    <section className="tsec" style={style} aria-labelledby="t-avail">
      <h3 id="t-avail">Availability</h3>
      <div className="cal">
        {months.map((mo) => (
          <div className="cal-m" key={mo.label}>
            <b>{mo.label}</b>
            <div className="cal-w" aria-hidden="true">
              {WEEKDAYS.map((w, i) => (
                <span key={i}>{w}</span>
              ))}
            </div>
            <ol aria-label={mo.label}>
              {Array.from({ length: mo.days }, (_, i) => {
                const d = i + 1;
                const k = key(mo.y, mo.m, d);
                const past = k < todayKey;
                const booked = !past && taken.has(k);
                const name = new Date(mo.y, mo.m, d).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
                return (
                  <li
                    key={k}
                    className={past ? "past" : booked ? "bk" : k === todayKey ? "now" : undefined}
                    style={d === 1 ? { gridColumnStart: mo.offset + 1 } : undefined}
                    aria-label={`${name}${booked ? ", booked" : past ? ", past" : ""}`}
                  >
                    {d}
                  </li>
                );
              })}
            </ol>
          </div>
        ))}
      </div>
      <p className="cal-k">
        <s aria-hidden="true">14</s> Booked<span aria-hidden="true">·</span>Every other date is open to enquire.
      </p>
    </section>
  );
}
