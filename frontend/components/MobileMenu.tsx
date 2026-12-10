"use client";

// Phones and tablets (app container under 860px): the tab bar at the bottom and the full-screen
// menu its last slot opens. The header and the bar stay on top while it is open, so the city switch
// and Close never move. Desktop has the inline nav instead and never shows either.

import Link from "next/link";
import { useLayoutEffect, useRef } from "react";
import { useSite } from "./site";
import { MOTTO, NAV, SOCIAL, section } from "./shell";
import { Img } from "./ui";
import { isHttp, money, priceOf, purchaseUrl, seedOf, soldOf } from "@/lib/format";
import { trackBuy } from "@/lib/track";
import { asksAfterBuying } from "@/lib/taste";

const FOCUSABLE = 'a[href],button:not([disabled]),[tabindex]:not([tabindex="-1"])';

const TABS = [
  ["/events", "Events"],
  ["/talent", "Talent"],
  ["/gallery", "Gallery"],
  ["/shop", "Shop"],
] as const;

/**
 * Option B: a slim floating bar for the thumb. Four sections by name, and Menu in the last slot
 * for everything else. A gold capsule glides to the current section and fades off elsewhere.
 */
export function TabBar({ open, onMenu, ref }: { open: boolean; onMenu: () => void; ref: React.Ref<HTMLButtonElement> }) {
  const { view } = useSite();
  const on = section(view);
  const at = TABS.findIndex(([href]) => href === on);
  return (
    <nav className="tabs" aria-label="Sections" style={{ "--i": Math.max(0, at) } as React.CSSProperties}>
      <span className={`knob${at < 0 || open ? " off" : ""}`} aria-hidden="true"></span>
      {TABS.map(([href, label]) => (
        <Link key={href} href={href} className={on === href ? "on" : ""} aria-current={on === href ? "page" : undefined}>
          {label}
        </Link>
      ))}
      <button ref={ref} className={`tm${open ? " open" : ""}`} aria-label="Menu" aria-expanded={open} aria-controls="menu" onClick={onMenu}>
        <span className="mw" aria-hidden="true">
          <span>Menu</span>
          <span>Close</span>
        </span>
      </button>
    </nav>
  );
}

export function MobileMenu({ open, close, button }: { open: boolean; close: () => void; button: React.RefObject<HTMLButtonElement | null> }) {
  const { view, global, bundle, city, openSheet } = useSite();
  const site = global.site;
  const on = section(view);
  const nav = NAV.filter(([href]) => site?.business_enabled || href !== "/business");
  const social = SOCIAL.filter(([k]) => isHttp(site?.[k]));
  const next = bundle?.events.find((e) => !e.is_cancelled) ?? null;
  const buy = next ? purchaseUrl(next, "menu") : "";
  const price = next ? priceOf(next) : null;
  const panel = useRef<HTMLDivElement>(null);
  const shut = useRef(close);
  useLayoutEffect(() => {
    shut.current = close;
  }, [close]);

  // Open: lock page scroll, Escape closes, Tab cycles between the Menu button and the menu.
  // Close: restore both. A layout effect, so a sheet opened from the menu in the same click locks
  // the page after this has unlocked it (see SheetHost).
  useLayoutEffect(() => {
    if (!open) return;
    const html = document.documentElement;
    const prev = html.style.overflow;
    html.style.overflow = "hidden";
    if (panel.current) panel.current.scrollTop = 0;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        shut.current();
        return;
      }
      if (e.key !== "Tab" || !panel.current || !button.current) return;
      const els = [button.current, ...panel.current.querySelectorAll<HTMLElement>(FOCUSABLE)].filter((x) => x.offsetParent !== null);
      const first = els[0],
        last = els[els.length - 1],
        at = document.activeElement as HTMLElement | null;
      if (!at || !els.includes(at)) {
        e.preventDefault();
        (e.shiftKey ? last : first).focus();
      } else if (e.shiftKey && at === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && at === last) {
        e.preventDefault();
        first.focus();
      }
    };
    // Widening past 860px hides the button (container query); the menu goes with it.
    const onResize = () => {
      if (button.current && getComputedStyle(button.current).display === "none") shut.current();
    };
    const btn = button.current,
      box = panel.current;
    document.addEventListener("keydown", onKey);
    addEventListener("resize", onResize);
    return () => {
      document.removeEventListener("keydown", onKey);
      removeEventListener("resize", onResize);
      html.style.overflow = prev;
      if (box?.contains(document.activeElement) || document.activeElement === document.body) btn?.focus({ preventScroll: true });
    };
  }, [open, button]);

  return (
    <div
      id="menu"
      ref={panel}
      className={`mnav${open ? " open" : ""}`}
      role="dialog"
      aria-modal="true"
      aria-label="Menu"
      inert={!open}
      // Any link inside closes the menu, including one to the page you are already on.
      onClick={(e) => {
        if ((e.target as HTMLElement).closest("a")) close();
      }}
    >
      <div className="wrap mnav-in">
        <nav aria-label="Sections">
          <ol className="mnav-l">
            {nav.map(([href, label], i) => (
              <li key={href} style={{ "--i": i } as React.CSSProperties}>
                <Link href={href} className={on === href ? "on" : ""} aria-current={on === href ? "page" : undefined}>
                  <span className="n" aria-hidden="true">
                    {String(i + 1).padStart(2, "0")}
                  </span>
                  <span className="mk">
                    <span>{label}</span>
                  </span>
                </Link>
              </li>
            ))}
          </ol>
        </nav>

        {next && (
          <div className="mnav-nx" style={{ "--i": nav.length } as React.CSSProperties}>
            <p className="mono">
              Next up{city ? ` in ${city.name}` : ""}
            </p>
            <a
              className="nx-card"
              href={`/events/${next.slug}`}
              onClick={(ev) => {
                ev.preventDefault();
                ev.stopPropagation();
                close();
                openSheet("event", next.slug);
              }}
            >
              <Img src={next.poster} alt={next.poster_alt || next.title} seed={seedOf(next.slug)} w={120} h={150} className="ph" />
              <span className="tx">
                <b>{next.title}</b>
                <span>
                  {next.local.date}
                  {next.local.time && ` · ${next.local.time}`}
                </span>
                <span>{next.venue.name}</span>
              </span>
              <span className="ar" aria-hidden="true">
                →
              </span>
            </a>
            {buy && (
              <div className="nx-buy">
                <span className="pr">{price === null ? "" : price === 0 ? <b>Free</b> : <>From <b>{money(next.currency_symbol, price)}</b></>}</span>
                <a
                  className="btn sm"
                  href={buy}
                  target={next.ticketing_mode === "simulation" ? undefined : "_blank"}
                  rel="noopener"
                  onClick={(ev) => {
                    ev.stopPropagation();
                    trackBuy(next.slug);
                    close();
                    if (asksAfterBuying(next)) setTimeout(() => openSheet("event", next.slug, { taste: true }));
                  }}
                >
                  {next.ticketing_mode === "simulation" ? (
                    <>
                      Get tickets · Nocheva <span className="ar">→</span>
                    </>
                  ) : soldOf(next) >= 100 ? (
                    <>
                      Join waitlist <span className="ar">→</span>
                    </>
                  ) : (
                    <>
                      Buy on {next.ticket_provider} <span className="ar">↗</span>
                    </>
                  )}
                </a>
              </div>
            )}
          </div>
        )}

        <p className="mnav-mt" style={{ "--i": nav.length + 1 } as React.CSSProperties}>
          {site?.tagline || MOTTO}
        </p>
        <div className="mnav-ft" style={{ "--i": nav.length + 2 } as React.CSSProperties}>
          {social.length > 0 && (
            <div className="ft-social">
              {social.map(([k, label, icon]) => (
                <a key={k} href={site?.[k]} target="_blank" rel="noopener noreferrer" aria-label={`House of Young on ${label}`}>
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    {icon}
                  </svg>
                </a>
              ))}
            </div>
          )}
          <Link href="/contact" className="ct">
            Contact <span aria-hidden="true">→</span>
          </Link>
        </div>
      </div>
    </div>
  );
}
