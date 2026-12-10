"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { useSite } from "./site";
import { MenuButton, MobileMenu } from "./MobileMenu";
import { beatEnv, stop } from "@/lib/audio";
import { fmtT, isHttp } from "@/lib/format";
import mark from "@/public/hoy-mark.jpg";

export const NAV = [
  ["/events", "Events"],
  ["/talent", "Talent"],
  ["/gallery", "Gallery"],
  ["/shop", "Shop"],
  ["/business", "Business"],
  ["/contact", "Contact"],
] as const;

export const MOTTO = "The Vision Is Ours.";

export const section = (path: string) => "/" + (path.split("/")[1] ?? "");

/** Ticks once a second; the value is only used to re-render clocks. */
export function useTick() {
  const [, set] = useState(0);
  useEffect(() => {
    const t = setInterval(() => set((n) => n + 1), 1000);
    return () => clearInterval(t);
  }, []);
}

function Clock() {
  const { city } = useSite();
  const [now, setNow] = useState<string | null>(null);
  useEffect(() => {
    if (!city) return;
    const f = () => setNow(`${city.name} ${fmtT(city.timezone, true)}`);
    f();
    const t = setInterval(f, 1000);
    return () => clearInterval(t);
  }, [city]);
  return (
    <span className="clock">
      <i></i>
      <span>{now ?? `${city?.name ?? ""} --:--:--`}</span>
    </span>
  );
}

function CitySwitch() {
  const { cities, slug, prime, switchCity, wipe } = useSite();
  const seg = useRef<HTMLDivElement>(null);
  const knob = useRef<HTMLSpanElement>(null);
  // The button lights up straight away; the data swaps under the wipe.
  const shown = wipe?.to.slug ?? slug;
  useLayoutEffect(() => {
    const move = () => {
      const on = seg.current?.querySelector<HTMLElement>("button.on"),
        k = knob.current;
      if (!on || !k) return;
      k.style.width = on.offsetWidth + "px";
      k.style.transform = `translateX(${on.offsetLeft - 3}px)`;
    };
    move();
    addEventListener("resize", move);
    document.fonts?.ready.then(move);
    return () => removeEventListener("resize", move);
  }, [shown, cities]);
  return (
    <div className="city" ref={seg}>
      <span className="knob" ref={knob}></span>
      {cities.map((c) => (
        <button
          key={c.slug}
          className={c.slug === shown ? "on" : ""}
          onPointerEnter={() => prime(c.slug)}
          onFocus={() => prime(c.slug)}
          onClick={() => switchCity(c.slug)}
        >
          {c.name}
        </button>
      ))}
    </div>
  );
}

export function Header() {
  const { view, global } = useSite();
  const on = section(view);
  const business = !!global.site?.business_enabled;
  const pathname = usePathname();
  // The menu belongs to the page it was opened on, so any navigation closes it.
  const [openAt, setOpenAt] = useState<string | null>(null);
  const open = openAt !== null && openAt === pathname;
  const close = () => setOpenAt(null);
  const menuBtn = useRef<HTMLButtonElement>(null);
  return (
    <>
      <header className={open ? "menu-open" : undefined}>
        <div className="wrap bar">
          <Link className="brand" href="/" aria-label="House of Young, home" onClick={close}>
            <span className="m">
              <Image src={mark} alt="" width={34} height={34} priority />
            </span>
            <span className="w">House of Young</span>
          </Link>
          <nav className="top">
            {NAV.filter(([href]) => business || href !== "/business").map(([href, label]) => (
              <Link key={href} href={href} className={on === href ? "on" : ""}>
                {label}
              </Link>
            ))}
          </nav>
          <div className="hr">
            <Clock />
            <CitySwitch />
            <MenuButton ref={menuBtn} open={open} onClick={() => setOpenAt(open ? null : pathname)} />
          </div>
        </div>
      </header>
      <MobileMenu open={open} close={close} button={menuBtn} />
    </>
  );
}

export const SOCIAL = [
  ["instagram_url", "Instagram", <><rect x="3.5" y="3.5" width="17" height="17" rx="5" /><circle cx="12" cy="12" r="4" /><circle cx="17.2" cy="6.8" r=".6" /></>],
  ["tiktok_url", "TikTok", <><path d="M14 3.5v11a3.5 3.5 0 1 1-3.5-3.5M14 3.5c.4 2.6 2.1 4.3 5 4.6" /></>],
  ["youtube_url", "YouTube", <><rect x="2.5" y="5.5" width="19" height="13" rx="4" /><path d="M10 9.2v5.6l4.8-2.8z" /></>],
] as const;

export function Footer() {
  const { global } = useSite();
  const site = global.site;
  const business = !!site?.business_enabled;
  const social = SOCIAL.filter(([k]) => isHttp(site?.[k]));
  return (
    <footer>
      <div className="wrap ft">
        <Link className="ft-brand" href="/" aria-label="House of Young, home">
          <Image src={mark} alt="" width={44} height={44} />
          <span>
            <b>House of Young</b>
            <em className="it">{site?.tagline || MOTTO}</em>
          </span>
        </Link>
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
        <nav className="ft-nav" aria-label="Footer">
          {[...NAV.filter(([href]) => business || href !== "/business"), ["/about", "About"] as const].map(([href, label]) => (
            <Link key={href} href={href}>
              {label}
            </Link>
          ))}
        </nav>
        <div className="ft-base">
          <span>© {new Date().getFullYear()} House of Young</span>
          <span className="ft-legal">
            <Link href="/privacy">Privacy</Link>
            <Link href="/legal">Legal notice</Link>
            <Link href="/terms">Terms</Link>
          </span>
          {site?.show_powered_by && <span className="ft-by">Powered by SME Analytica</span>}
        </div>
      </div>
    </footer>
  );
}

/**
 * Now playing: the HOY Radio pill, bottom-left over every page. The dock has no height; the pill hangs
 * from its bottom edge, clear of the safe-area inset (--dock-h). Keep .np inside .dock.
 */
export function Dock() {
  const { playing, records, grooves, cur, onAir } = useSite();
  const e = records[cur];
  const eq = useRef<HTMLSpanElement>(null);
  // The pill's eq bars follow the beat on every page (the hero's loop only runs on Home).
  useEffect(() => {
    if (!playing) return;
    let raf = 0;
    const f = (now: number) => {
      const env = beatEnv(now, 104);
      eq.current?.querySelectorAll<HTMLElement>("i").forEach((b, i) => {
        b.style.height = Math.max(0.15, Math.min(1, 0.25 + env * (0.5 + 0.5 * Math.sin(now / 90 + i * 1.7)))) * 100 + "%";
      });
      raf = requestAnimationFrame(f);
    };
    raf = requestAnimationFrame(f);
    return () => cancelAnimationFrame(raf);
  }, [playing]);
  return (
    <div className="dock">
      <div className={`np${playing ? " on" : ""}`}>
        <span className="vin"></span>
        <span className="eq" ref={eq}>
          <i></i>
          <i></i>
          <i></i>
          <i></i>
        </span>
        <span>{onAir ? `HOY Radio · ${onAir.title} by ${onAir.artist}` : e ? `HOY Radio · ${grooves[cur]?.label} · ${grooves[cur]?.bpm} BPM` : ""}</span>
        <button aria-label="Stop" onClick={() => stop()}>
          ■
        </button>
      </div>
    </div>
  );
}
