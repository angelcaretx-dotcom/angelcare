import type { MetadataRoute } from "next";
import { siteConfig } from "@/lib/site-config";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: {
      userAgent: "*",
      allow: "/",
      // Private rider pages (ADR 0031), the facility portal (ADR 0042), and
      // paying an emailed price (ADR 0050): the pages after a payment, and
      // the pay links themselves, which belong to one customer each.
      disallow: ["/account", "/facility", "/payment", "/pay"],
    },
    sitemap: `${siteConfig.url}/sitemap.xml`,
  };
}
