import type { NextConfig } from "next";

// The Django API, also reachable at this site's own /api/ (ADR 0031): the
// rider pages call it same-origin, so their sign-in cookie belongs to this
// site and is never sent cross-site.
const apiBase = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");

// The pay link in a price email (ADR 0050) is `<this site>/pay/<token>`.
// The token is Django's signed value: letters, digits, "-", "_" and ":".
// Some mail programs rewrite ":" as "%3A", so that spelling is accepted
// too. Anything else under /pay/ is not a pay link and gets the 404 page.
const PAY_TOKEN ="(?:[A-Za-z0-9_:-]|%3[Aa])+";

const nextConfig: NextConfig = {
  async redirects() {
    return [
      {
        // The page that takes the payment is on the API's address, not on
        // this website: this only sends the customer there. A redirect, not
        // a rewrite, so the button on that page posts to the server that
        // made it. Temporary (307): never cached as a permanent rule.
        source: `/pay/:token(${PAY_TOKEN})`,
        destination: `${apiBase}/pay/:token/`,
        permanent: false,
      },
    ];
  },
  async rewrites() {
    return [
      {
        // Django's URLs end in "/"; Next.js strips trailing slashes, so
        // add it back on the way through.
        source: "/api/:path*",
        destination: `${apiBase}/api/:path*/`,
      },
    ];
  },
};

export default nextConfig;
