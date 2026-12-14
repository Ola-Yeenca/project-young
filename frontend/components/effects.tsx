"use client";

// Global behaviours from the prototype that act on markup by class/attribute:
// grain noise, scroll reveals, magnetic buttons, cursor peeks with inertia, strip drift,
// parallax and drag. Same constants as the prototype.

import { useEffect } from "react";
import { field } from "@/lib/art";

type PeekState = { x: number; y: number; vx: number; tx?: number; ty?: number };

export function Effects() {
  useEffect(() => {
    // Only touch nodes React has already hydrated (they carry React's fiber key); changing a
    // server-rendered node before its boundary hydrates causes a hydration mismatch. Cache hits
    // in a WeakSet so we never call Object.keys(el) inside a hot animation loop.
    const hydratedCache = new WeakSet<Element>();
    const hydrated = (el: Element) => {
      if (hydratedCache.has(el)) return true;
      if (Object.keys(el).some((k) => k.startsWith("__reactFiber$"))) {
        hydratedCache.add(el);
        return true;
      }
      return false;
    };
    const RM = matchMedia("(prefers-reduced-motion: reduce)").matches;

    /* ---- scroll reveals: [data-rv] → data-rvs="pre" until in view, then "seen" ---- */
    const io = new IntersectionObserver(
      (es) =>
        es.forEach((en) => {
          if (en.isIntersecting) {
            (en.target as HTMLElement).dataset.rvs = "seen";
            io.unobserve(en.target);
          }
        }),
      { rootMargin: "0px 0px -6% 0px" },
    );
    const reveal = () => {
      const vh = window.innerHeight;
      document.querySelectorAll<HTMLElement>("[data-rv]:not([data-rvs])").forEach((el) => {
        if (!hydrated(el)) return;
        if (!el.offsetParent && getComputedStyle(el).position !== "fixed") return;
        const r = el.getBoundingClientRect();
        if (r.top < vh && r.bottom > 0) {
          el.dataset.rvs = "seen";
          return;
        }
        el.dataset.rvs = "pre";
        io.observe(el);
      });
    };

    /* ---- on-demand rAF: only ticks when a peek is moving or a .strip is in view ---- */
    let raf = 0,
      last = 0;
    const PK = new Map<HTMLElement, PeekState>();
    const observedStrips = new WeakSet<HTMLElement>();
    const visibleStrips = new Set<HTMLElement>();

    const startLoop = () => {
      if (raf || document.hidden) return;
      last = 0;
      raf = requestAnimationFrame(frame);
    };

    const stripIo = new IntersectionObserver((es) => {
      es.forEach((en) => {
        const el = en.target as HTMLElement;
        if (en.isIntersecting) visibleStrips.add(el);
        else visibleStrips.delete(el);
      });
      if (visibleStrips.size > 0 && !RM) startLoop();
    });
    const scanStrips = () => {
      document.querySelectorAll<HTMLElement>(".strip").forEach((s) => {
        if (observedStrips.has(s)) return;
        observedStrips.add(s);
        stripIo.observe(s);
      });
    };

    let queued = 0;
    const mo = new MutationObserver(() => {
      if (queued) return;
      queued = requestAnimationFrame(() => {
        queued = 0;
        reveal();
        scanStrips();
      });
    });
    mo.observe(document.body, { childList: true, subtree: true });
    reveal();
    scanStrips();
    // Hydration doesn't mutate the DOM, so rescan briefly while streamed boundaries hydrate.
    let scans = 0;
    const rescan = setInterval(() => {
      reveal();
      scanStrips();
      if (++scans >= 20) clearInterval(rescan);
    }, 150);

    /* ---- magnetic buttons ---- */
    const onMag = (e: PointerEvent) => {
      if (e.pointerType !== "mouse" || RM) return;
      const m = (e.target as Element).closest?.(".mag") as HTMLElement | null;
      document.querySelectorAll<HTMLElement>(".mag[data-pull]").forEach((x) => {
        if (x !== m) {
          delete x.dataset.pull;
          x.style.translate = "";
        }
      });
      if (!m || !hydrated(m)) return;
      const r = m.getBoundingClientRect(),
        dx = e.clientX - (r.left + r.width / 2),
        dy = e.clientY - (r.top + r.height / 2);
      m.dataset.pull = "1";
      m.style.translate = `${(dx * 0.22).toFixed(1)}px ${(dy * 0.3).toFixed(1)}px`;
    };

    /* ---- cursor peeks with inertia ---- */
    const onPeek = (e: PointerEvent) => {
      if (e.pointerType === "touch") return;
      const item = (e.target as Element).closest?.("[data-peek]") as HTMLElement | null;
      document.querySelectorAll<HTMLElement>(".peek.on").forEach((p) => {
        if (!item || !p.parentElement!.contains(item)) p.classList.remove("on");
      });
      if (!item) return;
      const wrap = item.closest("[data-peekwrap]");
      if (!wrap) return;
      const pk = wrap.querySelector<HTMLElement>(":scope > .peek");
      if (!pk) return;
      const r = wrap.getBoundingClientRect();
      let s = PK.get(pk);
      // Roster names are wide serif lines: keep the card clear of the hovered name, not on it.
      const nm = item.querySelector(".nm");
      const clear = nm ? nm.getBoundingClientRect().right - r.left + 130 : -Infinity;
      const tx = Math.max(e.clientX - r.left + 140, clear),
        ty = e.clientY - r.top;
      if (!s) {
        s = { x: tx, y: ty, vx: 0 };
        PK.set(pk, s);
      }
      s.tx = tx;
      s.ty = ty;
      const key = item.dataset.peek!;
      if (pk.dataset.k !== key) {
        pk.dataset.k = key;
        const cv = pk.querySelector("canvas")!,
          img = pk.querySelector("img")!;
        if (key.startsWith("seed:")) {
          field(cv, +key.slice(5), 320, 400);
          cv.hidden = false;
          img.hidden = true;
        } else {
          img.src = key;
          img.hidden = false;
          cv.hidden = true;
        }
        pk.classList.remove("on");
        void pk.offsetWidth;
      }
      pk.classList.add("on");
      startLoop();
    };
    const peeks = () => {
      let active = false;
      PK.forEach((s, pk) => {
        if (!pk.isConnected) {
          PK.delete(pk);
          return;
        }
        if (s.tx == null) return;
        const dx = s.tx - s.x,
          dy = s.ty! - s.y;
        if (Math.abs(dx) < 0.05 && Math.abs(dy) < 0.05 && Math.abs(s.vx) < 0.05) {
          if (!pk.classList.contains("on")) return;
          s.x = s.tx;
          s.y = s.ty!;
          s.vx = 0;
          pk.style.transform = `translate(${s.x}px,${s.y}px) translate(-50%,-50%) rotate(0deg)`;
          return;
        }
        active = true;
        const nx = s.x + dx * 0.16,
          ny = s.y + dy * 0.16;
        s.vx = nx - s.x;
        s.x = nx;
        s.y = ny;
        pk.style.transform = `translate(${s.x}px,${s.y}px) translate(-50%,-50%) rotate(${Math.max(-14, Math.min(14, s.vx * 0.6)).toFixed(2)}deg)`;
      });
      return active;
    };

    /* ---- strips: slow drift + parallax + mouse drag (batched read -> write, zero reflow thrash) ---- */
    let stripHover = false;
    // Fractional drift position per strip: scrollLeft rounds to whole (device) pixels, so adding
    // .4px a frame directly (as the prototype did) barely moves on 1x screens.
    const driftX = new WeakMap<HTMLElement, number>();
    const onOver = (e: PointerEvent) => {
      stripHover = !!(e.target as Element).closest?.(".strip");
    };
    const strips = (dt: number) => {
      if (RM || visibleStrips.size === 0) return false;
      // Phase 1: all layout reads before any writes to avoid read-after-write synchronous reflows.
      const scrollWrites: [HTMLElement, number][] = [];
      const xformWrites: [HTMLElement, string][] = [];
      let anyVisible = false;
      visibleStrips.forEach((s) => {
        if (!s.isConnected) {
          visibleStrips.delete(s);
          return;
        }
        if (!s.offsetParent || !hydrated(s)) return;
        anyVisible = true;
        let scrollDelta = 0;
        if (s.hasAttribute("data-drift") && !stripHover && !s.dataset.drag) {
          const curLeft = s.scrollLeft;
          let x = driftX.get(s) ?? curLeft;
          if (Math.abs(x - curLeft) > 2) x = curLeft; // user scrolled or dragged
          x += dt * 0.025;
          if (x >= s.scrollWidth - s.clientWidth - 1) x = 0;
          driftX.set(s, x);
          scrollDelta = x - curLeft;
          scrollWrites.push([s, x]);
        }
        const r = s.getBoundingClientRect(),
          cx = r.left + r.width / 2;
        if (r.width <= 0) return;
        s.querySelectorAll<HTMLElement>(".ph canvas,.ph img").forEach((c) => {
          const b = c.parentElement!.getBoundingClientRect(),
            off = (b.left - scrollDelta + b.width / 2 - cx) / r.width;
          xformWrites.push([c, `translateX(${(-off * 7).toFixed(2)}%)`]);
        });
      });
      // Phase 2: apply all writes together.
      for (const [s, x] of scrollWrites) s.scrollLeft = x;
      for (const [c, tf] of xformWrites) c.style.transform = tf;
      return anyVisible;
    };
    const onDown = (e: PointerEvent) => {
      const s = (e.target as Element).closest?.(".strip") as HTMLElement | null;
      if (!s || e.pointerType === "touch") return;
      const x = e.clientX,
        l = s.scrollLeft;
      s.dataset.drag = "1";
      s.style.cursor = "grabbing";
      startLoop();
      const mv = (ev: PointerEvent) => {
        s.scrollLeft = l - (ev.clientX - x);
      };
      const up = () => {
        delete s.dataset.drag;
        s.style.cursor = "";
        removeEventListener("pointermove", mv);
        removeEventListener("pointerup", up);
      };
      addEventListener("pointermove", mv);
      addEventListener("pointerup", up);
    };

    const frame = (now: number) => {
      raf = 0;
      if (document.hidden) return;
      const dt = Math.min(50, now - (last || now));
      last = now;
      const keepPeeks = peeks();
      const keepStrips = strips(dt);
      if (keepPeeks || keepStrips) raf = requestAnimationFrame(frame);
    };

    const onVis = () => {
      if (!document.hidden && (visibleStrips.size > 0 || PK.size > 0)) startLoop();
    };
    document.addEventListener("visibilitychange", onVis);
    document.addEventListener("pointermove", onMag);
    document.addEventListener("pointermove", onPeek);
    document.addEventListener("pointerover", onOver);
    document.addEventListener("pointerdown", onDown);
    return () => {
      cancelAnimationFrame(raf);
      clearInterval(rescan);
      mo.disconnect();
      io.disconnect();
      stripIo.disconnect();
      document.removeEventListener("visibilitychange", onVis);
      document.removeEventListener("pointermove", onMag);
      document.removeEventListener("pointermove", onPeek);
      document.removeEventListener("pointerover", onOver);
      document.removeEventListener("pointerdown", onDown);
    };
  }, []);

  return null;
}
