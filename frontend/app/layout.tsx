import type { Metadata, Viewport } from "next";
import { Cormorant_Garamond, Geist } from "next/font/google";
import { cookies } from "next/headers";
import { Suspense } from "react";
import { getCity, getGlobal } from "@/lib/server";
import { SITE_URL } from "@/lib/site-url";
import { SiteProvider } from "@/components/site";
import { Dock, Footer, Header } from "@/components/shell";
import { Analytics } from "@/components/analytics";
import { Effects } from "@/components/effects";
import { SheetHost } from "@/components/sheets/SheetHost";
import { ShellSkeleton } from "@/components/skeleton";
import "./globals.css";

// Self-hosted faces keep their family names ("Geist", "Cormorant Garamond"), so globals.css names
// them directly, exactly as the prototype does. The generated variables are deliberately not used:
// they carry a size-adjusted Arial "Fallback" face (Turbopack ignores adjustFontFallback: false)
// that would draw glyphs these fonts lack (← → ↗ ✦ ■) instead of the system-ui fallback.
// One serif for display, one sans for everything else (labels included); no monospace.
const geist = Geist({ variable: "--font-geist", subsets: ["latin"], weight: ["400", "500"], adjustFontFallback: false });
const display = Cormorant_Garamond({
  variable: "--font-display",
  subsets: ["latin"],
  weight: ["400", "500"],
  style: ["normal", "italic"],
  adjustFontFallback: false,
});

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: { default: "House of Young", template: "%s · House of Young" },
  description:
    "House of Young (HOY) runs events and represents artists in Valencia and Lagos, and makes its own merch. The Vision Is Ours.",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1, viewportFit: "cover" };

async function Site({ children }: { children: React.ReactNode }) {
  const jar = await cookies();
  const want = jar.get("hoy_city")?.value;
  // Returning visitors already have a city cookie: fetch its bundle alongside global data.
  const [global, prefetched] = await Promise.all([getGlobal(), want ? getCity(want).catch(() => null) : Promise.resolve(null)]);
  const slug = global.cities.find((c) => c.slug === want)?.slug ?? global.cities[0]?.slug;
  const initial = slug ? (slug === want && prefetched ? prefetched : await getCity(slug)) : null;
  return (
    <SiteProvider global={global} initial={initial}>
      <Header />
      <main>{children}</main>
      <Footer />
      <Dock />
      <SheetHost />
      <Effects />
    </SiteProvider>
  );
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${geist.variable} ${display.variable}`}>
      <body>
        <div className="app">
          <Suspense fallback={<ShellSkeleton />}>
            <Site>{children}</Site>
          </Suspense>
          <Analytics />
        </div>
      </body>
    </html>
  );
}
