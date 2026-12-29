import type { MetadataRoute } from "next";

const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL || "https://adim-adim-tau.vercel.app";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: [
      {
        userAgent: "*",
        allow: ["/", "/tr", "/en", "/tr/privacy", "/en/privacy"],
        disallow: ["/api/", "/tr/admin", "/en/admin", "/tr/account", "/en/account", "/tr/history", "/en/history"],
      },
    ],
    sitemap: `${SITE_URL}/sitemap.xml`,
  };
}
