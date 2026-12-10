// Canvas art ported from the prototype: field() is the stand-in image used only when a real
// image is missing; record() draws the vinyl, with the event poster as its base art.

// Stand-in palettes: black, charcoal, bronze, gold and ivory only. [0] is the dark ground (light
// text sits on this art); [1] and [2] are the glows. Six-digit hex: the code appends "00" for alpha.
export const PAL = [
  ["#14110D", "#C8A464", "#EEE8DC"],
  ["#0F0E0C", "#8C6E3C", "#D9BC83"],
  ["#1A1712", "#6B5330", "#C8A464"],
  ["#0A0908", "#B08D52", "#5A4A33"],
  ["#17140F", "#D9BC83", "#3A3127"],
  ["#100E0B", "#9C7B45", "#E3D6BC"],
  ["#1C1915", "#C8A464", "#4A4136"],
  ["#0D0C0A", "#7A6140", "#CBB48A"],
  ["#191510", "#A88A58", "#EEE8DC"],
]

export function rng(s: number) {
  let x = (s + 1) * 9301 + 49297;
  return () => (x = (x * 9301 + 49297) % 233280) / 233280;
}

function grainPx(g: CanvasRenderingContext2D, w: number, h: number, r: () => number, a: number) {
  let id: ImageData;
  try {
    id = g.getImageData(0, 0, w, h); // throws if a cross-origin poster tainted the canvas
  } catch {
    return;
  }
  const d = id.data;
  for (let i = 0; i < d.length; i += 4) {
    const n = (r() - 0.5) * a;
    d[i] += n;
    d[i + 1] += n;
    d[i + 2] += n;
  }
  g.putImageData(id, 0, 0);
}

export function field(cv: HTMLCanvasElement, seed: number, w: number, h: number) {
  cv.width = w;
  cv.height = h;
  const g = cv.getContext("2d", { willReadFrequently: true })!,
    r = rng(seed),
    p = PAL[seed % PAL.length];
  g.fillStyle = p[0];
  g.fillRect(0, 0, w, h);
  for (let i = 0; i < 8; i++) {
    const x = r() * w,
      y = r() * h,
      rad = (0.3 + r() * 0.7) * Math.max(w, h),
      c = p[1 + (i % 2)],
      gr = g.createRadialGradient(x, y, 0, x, y, rad);
    gr.addColorStop(0, c);
    gr.addColorStop(1, c + "00");
    g.globalAlpha = 0.45 + r() * 0.45;
    g.fillStyle = gr;
    g.fillRect(0, 0, w, h);
  }
  g.globalAlpha = 1;
  grainPx(g, w, h, r, 12);
}

/** Draws an image to cover a w×h box (object-fit: cover). */
function cover(g: CanvasRenderingContext2D, img: CanvasImageSource & { width: number; height: number }, w: number, h: number) {
  const s = Math.max(w / img.width, h / img.height),
    iw = img.width * s,
    ih = img.height * s;
  g.drawImage(img, (w - iw) / 2, (h - ih) / 2, iw, ih);
}

export function record(cv: HTMLCanvasElement, seed: number, poster?: HTMLImageElement | null) {
  const S = 900,
    g = cv.getContext("2d", { willReadFrequently: true })!,
    r = rng(seed + 100),
    p = PAL[seed % PAL.length];
  cv.width = cv.height = S;
  const c = S / 2;
  g.save();
  g.beginPath();
  g.arc(c, c, c, 0, 7);
  g.clip();
  if (poster && poster.naturalWidth) {
    cover(g, poster, S, S);
  } else {
    g.fillStyle = p[0];
    g.fillRect(0, 0, S, S);
    for (let i = 0; i < 7; i++) {
      const x = r() * S,
        y = r() * S,
        rad = (0.35 + r() * 0.6) * S,
        col = p[1 + (i % 2)],
        gr = g.createRadialGradient(x, y, 0, x, y, rad);
      gr.addColorStop(0, col);
      gr.addColorStop(1, col + "00");
      g.globalAlpha = 0.5 + r() * 0.4;
      g.fillStyle = gr;
      g.fillRect(0, 0, S, S);
    }
    g.globalAlpha = 1;
  }
  for (let rad = c * 0.36; rad < c * 0.97; rad += 2.2 + r() * 2.2) {
    g.beginPath();
    g.arc(c, c, rad, 0, 7);
    g.strokeStyle = `rgba(0,0,0,${0.05 + r() * 0.08})`;
    g.lineWidth = 0.8;
    g.stroke();
  }
  [c * 0.52, c * 0.71, c * 0.86].forEach((rad) => {
    g.beginPath();
    g.arc(c, c, rad, 0, 7);
    g.strokeStyle = "rgba(255,255,255,.14)";
    g.lineWidth = 1.2;
    g.stroke();
  });
  // a light streak so the rotation reads
  const lg = g.createLinearGradient(c, 0, c + 40, S);
  lg.addColorStop(0, "rgba(255,255,255,0)");
  lg.addColorStop(0.5, "rgba(255,255,255,.10)");
  lg.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = lg;
  g.beginPath();
  g.moveTo(c, c);
  g.arc(c, c, c, -1.75, -1.45);
  g.closePath();
  g.fill();
  g.beginPath();
  g.arc(c, c, c - 2, 0, 7);
  g.strokeStyle = "rgba(0,0,0,.35)";
  g.lineWidth = 4;
  g.stroke();
  grainPx(g, S, S, r, 10);
  g.restore();
}

/** Loads an image for canvas use; resolves null on failure so callers fall back to field art. */
export function loadImage(src: string | null | undefined): Promise<HTMLImageElement | null> {
  const one = (cors: boolean) =>
    new Promise<HTMLImageElement | null>((res) => {
      const img = new Image();
      if (cors) img.crossOrigin = "anonymous";
      img.decoding = "async";
      img.onload = () => res(img);
      img.onerror = () => res(null);
      img.src = src!;
    });
  // CORS first so the grain pass can read pixels; without CORS headers, load it plain (no grain).
  return src ? one(true).then((img) => img ?? one(false)) : Promise.resolve(null);
}
