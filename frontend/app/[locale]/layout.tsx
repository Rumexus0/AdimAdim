import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono, Newsreader } from "next/font/google";
import { NextIntlClientProvider } from "next-intl";
import { setRequestLocale } from "next-intl/server";
import { ThemeProvider } from "next-themes";
import { notFound } from "next/navigation";
import { routing } from "@/i18n/routing";
import "../globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin", "latin-ext"],
  display: "swap",
});
const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin", "latin-ext"],
  display: "swap",
});
const newsreader = Newsreader({
  variable: "--font-display",
  subsets: ["latin", "latin-ext"],
  weight: ["400", "500", "600"],
  display: "swap",
});

export function generateStaticParams() {
  return routing.locales.map((locale) => ({ locale }));
}

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  maximumScale: 5,
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f6f4ef" },
    { media: "(prefers-color-scheme: dark)", color: "#141413" },
  ],
};

const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL || "https://adim-adim-tau.vercel.app";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: {
    default: "AdimAdim AI — Tüm Dersler İçin Adım Adım Soru Çözücü",
    template: "%s | AdimAdim AI",
  },
  description:
    "Fotoğraftan matematik, fizik, kimya, biyoloji, Türkçe ve diğer ders sorularını okuyup analiz ederek adım adım çözen öğretici uygulama.",
  keywords: [
    "AdimAdim AI",
    "Adım Adım",
    "soru çözücü",
    "yapay zeka ödev yardımcısı",
    "matematik soru çözücü",
    "step by step solver",
  ],
  robots: {
    index: true,
    follow: true,
    googleBot: {
      index: true,
      follow: true,
    },
  },
  openGraph: {
    type: "website",
    siteName: "AdimAdim AI",
    title: "AdimAdim AI — Tüm Dersler İçin Adım Adım Soru Çözücü",
    description:
      "Fotoğraftan matematik, fizik, kimya, biyoloji, Türkçe ve diğer ders sorularını okuyup analiz ederek adım adım çözen öğretici uygulama.",
    url: SITE_URL,
  },
  twitter: {
    card: "summary",
    title: "AdimAdim AI — Tüm Dersler İçin Adım Adım Soru Çözücü",
    description:
      "Fotoğraftan soruları okuyup analiz ederek adım adım çözen öğretici uygulama.",
  },
  manifest: "/manifest.webmanifest",
  icons: { icon: "/icon.svg", apple: "/icon.svg" },
  appleWebApp: {
    capable: true,
    title: "AdimAdim AI",
    statusBarStyle: "default",
  },
  formatDetection: { telephone: false },
};

export default async function LocaleLayout({
  children,
  params,
}: {
  children: React.ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  if (!routing.locales.includes(locale as "tr" | "en")) {
    notFound();
  }
  setRequestLocale(locale);
  const messages = (await import(`../../messages/${locale}.json`)).default;

  return (
    <html lang={locale} suppressHydrationWarning>
      <body className={`${geistSans.variable} ${geistMono.variable} ${newsreader.variable} antialiased`}>
        <ThemeProvider attribute="class" defaultTheme="system" enableSystem>
          <NextIntlClientProvider locale={locale} messages={messages}>
            {children}
          </NextIntlClientProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
