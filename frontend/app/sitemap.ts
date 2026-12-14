import type { MetadataRoute } from "next";
import { getCity, getGlobal } from "@/lib/server";
import { SITE_URL } from "@/lib/site-url";

// Every page worth finding: the fixed ones, then each city's events (upcoming and past) and talent.
// /tonight/* and album links are left out; they're noindex or the gallery under another address.
const FIXED = ["", "/events", "/talent", "/gallery", "/shop", "/about", "/contact", "/privacy", "/terms", "/legal"];

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const { cities, site } = await getGlobal();
  const bundles = await Promise.all(cities.map((c) => getCity(c.slug)));
  const paths = new Set(FIXED);
  if (site?.business_enabled) paths.add("/business");
  for (const b of bundles) {
    for (const e of [...b.events, ...b.past]) paths.add(`/events/${e.slug}`);
    for (const t of b.talent) paths.add(`/talent/${t.slug}`);
  }
  return [...paths].map((p) => ({ url: SITE_URL + p }));
}
