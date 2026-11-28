/**
 * Checks against the real prerendered HTML from `next build` (ADR 0022)
 * -- what visitors and search engines actually receive, not a component
 * rendered in isolation. Run `npm run build` first.
 */
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { JSDOM } from "jsdom";
import { describe, expect, it } from "vitest";
import sitemap from "@/app/sitemap";
import { siteConfig } from "@/lib/site-config";

const APP_DIR = join(__dirname, "../../.next/server/app");
const PUBLIC_DIR = join(__dirname, "../../public");

if (!existsSync(APP_DIR)) {
  throw new Error(`No build output at ${APP_DIR} -- run \`npm run build\` first.`);
}

// Framework-generated error pages, not site content.
const FRAMEWORK_PAGES = new Set(["_not-found.html", "_global-error.html"]);

// Private rider pages (ADR 0031), the facility portal (ADR 0042) and the pages after a card payment
// (ADR 0050): real routes, deliberately not in the sitemap.
const PRIVATE_ROUTES = [
  "/account",
  "/account/login",
  "/account/forgot-password",
  "/account/set-password",
  "/account/reset-password",
  "/account/profile",
  "/facility",
  "/facility/login",
  "/facility/book",
  "/facility/forgot-password",
  "/facility/set-password",
  "/facility/reset-password",
  "/payment/received",
  "/payment/cancelled",
];

const routes = sitemap().map((entry) => new URL(entry.url).pathname);

function fileForRoute(route: string): string {
  return route === "/" ? "index.html" : `${route.slice(1)}.html`;
}

function load(file: string): Document {
  return new JSDOM(readFileSync(join(APP_DIR, file), "utf8")).window.document;
}

/**
 * Visible text, one text node at a time joined by spaces. (`textContent`
 * glues adjacent elements together -- "Phone817-766-9228Email..." -- and
 * includes the RSC payload inside <script> tags.)
 */
function visibleText(doc: Document): string {
  const walker = doc.createTreeWalker(doc.body, 4 /* NodeFilter.SHOW_TEXT */);
  const parts: string[] = [];
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const tag = node.parentElement?.tagName;
    if (tag !== "SCRIPT" && tag !== "STYLE") parts.push(node.textContent ?? "");
  }
  return parts.join(" ");
}

const pages = routes.map((route) => ({ route, file: fileForRoute(route) }));

describe("sitemap", () => {
  it("lists every prerendered page, and every listed page exists", () => {
    const built = readdirSync(APP_DIR)
      .filter((f) => f.endsWith(".html") && !FRAMEWORK_PAGES.has(f) && f !== "account.html" && f !== "facility.html")
      .sort();
    expect(built).toEqual(pages.map((p) => p.file).sort());
  });

  it("uses the canonical site URL", () => {
    for (const entry of sitemap()) {
      expect(entry.url.startsWith(siteConfig.url)).toBe(true);
    }
  });
});

describe.each(pages)("$route", ({ file }) => {
  const doc = load(file);

  it("has a title and a meta description", () => {
    expect(doc.title.trim()).not.toBe("");
    expect(doc.querySelector('meta[name="description"]')?.getAttribute("content")?.trim()).toBeTruthy();
  });

  it("has exactly one h1", () => {
    expect(doc.querySelectorAll("h1")).toHaveLength(1);
  });

  it("gives every image an alt attribute", () => {
    const missing = [...doc.querySelectorAll("img")]
      .filter((img) => !img.hasAttribute("alt"))
      .map((img) => img.getAttribute("src"));
    expect(missing).toEqual([]);
  });

  it("has no internal links to pages or files that don't exist", () => {
    const broken = [...doc.querySelectorAll('a[href^="/"]')]
      .map((a) => a.getAttribute("href")!.split(/[?#]/)[0])
      .filter(
        (path) =>
          !routes.includes(path) && !PRIVATE_ROUTES.includes(path) && !existsSync(join(PUBLIC_DIR, path)),
      );
    expect(broken).toEqual([]);
  });

  it("only uses the real AngelCare phone number, and shows no email address", () => {
    // Never-invent-facts guard: every contact detail must come from
    // site-config.ts (sourced from docs/business-decisions-log.md).
    const hrefs = [...doc.querySelectorAll("a[href]")].map((a) => a.getAttribute("href")!);
    for (const tel of hrefs.filter((h) => h.startsWith("tel:"))) {
      expect(tel).toBe(siteConfig.phoneHref);
    }
    // No email address is published (owner, 2026-11-05; ADR 0033).
    expect(hrefs.filter((h) => h.startsWith("mailto:"))).toEqual([]);
    const text = visibleText(doc);
    const phones = text.match(/\(?\b\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b/g) ?? [];
    // 911 is mentioned (emergency disclaimer) but never in this format.
    expect([...new Set(phones)].filter((p) => p !== siteConfig.phone)).toEqual([]);
    const emails = text.match(/[\w.+-]+@[\w-]+(?:\.[\w-]+)+/g) ?? [];
    expect(emails).toEqual([]);
  });
});

describe("page titles", () => {
  it("are unique across the site", () => {
    const titles = pages.map(({ file }) => load(file).title);
    expect(new Set(titles).size).toBe(titles.length);
  });
});

describe("/request", () => {
  it("ships the trip request form with every field the API needs", () => {
    const form = load("request.html").querySelector("form");
    expect(form).not.toBeNull();
    const names = [...form!.querySelectorAll("[name]")].map((el) => el.getAttribute("name"));
    for (const name of [
      "full_name",
      "phone",
      "email",
      "pickup_street",
      "pickup_city",
      "pickup_state",
      "pickup_zip",
      "dropoff_street",
      "dropoff_city",
      "dropoff_state",
      "dropoff_zip",
      "return_ride",
      "pickup_date",
      "pickup_time",
      "service_type",
    ]) {
      expect(names).toContain(name);
    }
  });
});

describe.each(PRIVATE_ROUTES.map((route) => ({ route, file: fileForRoute(route) })))(
  "private $route",
  ({ file }) => {
    it("exists and is never indexed", () => {
      const robots = load(file).querySelector('meta[name="robots"]')?.getAttribute("content") ?? "";
      expect(robots).toMatch(/noindex/);
    });
  },
);

describe("paying an emailed price (ADR 0050)", () => {
  const manifest = JSON.parse(readFileSync(join(APP_DIR, "../../routes-manifest.json"), "utf8")) as {
    redirects: { source: string; destination: string; statusCode: number; regex: string }[];
  };
  const pay = manifest.redirects.filter((r) => r.source.startsWith("/pay/"));
  // The shape of a pay link's token: three parts of letters, digits, "-" and "_", joined by ":".
  const token = "ImY0N2FjMTBiLTU4Y2MtNDM3Mi1hNTY3LTBlMDJiMmMzZDQ3OSI:1tGxYz:Q-x_7Zk0aB3dEfGhIjKlMnOpQrStUvWxYz012345678";

  it("sends a pay link to the API's pay page, as a temporary redirect", () => {
    expect(pay).toHaveLength(1);
    expect(pay[0].statusCode).toBe(307);
    expect(pay[0].destination).toMatch(/^https?:\/\/[^/]+\/pay\/:token\/$/);
    const pattern = new RegExp(pay[0].regex);
    expect(pattern.test(`/pay/${token}`)).toBe(true);
    // A mail program that rewrites ":" as "%3A" still gets through.
    expect(pattern.test(`/pay/${token.replaceAll(":", "%3A")}`)).toBe(true);
  });

  it("does not redirect anything that isn't a pay link", () => {
    const pattern = new RegExp(pay[0].regex);
    for (const path of [
      "/pay",
      "/payment/received",
      "/payment/cancelled",
      `/pay/${token}/more`,
      "/pay/a.b",
      "/pay/a%2Fb",
      "/pay/a b",
      "/pay/<script>",
      "/pay/..%2Fadmin",
    ]) {
      expect(pattern.test(path), path).toBe(false);
    }
  });

  it("has no page at /payment or /pay, only the two pages after a payment", () => {
    expect(existsSync(join(APP_DIR, "payment.html"))).toBe(false);
    expect(existsSync(join(APP_DIR, "pay.html"))).toBe(false);
    expect(existsSync(join(APP_DIR, "payment/received.html"))).toBe(true);
    expect(existsSync(join(APP_DIR, "payment/cancelled.html"))).toBe(true);
  });

  it("says in plain words what happened, and shows no amount, reference or email address", () => {
    const received = visibleText(load("payment/received.html")).replace(/\s+/g, " ");
    expect(received).toContain("Thank you");
    expect(received).toContain("We received your payment. We will schedule your ride and confirm it by email.");
    const cancelled = visibleText(load("payment/cancelled.html")).replace(/\s+/g, " ");
    expect(cancelled).toContain("No payment was taken");
    expect(cancelled).toContain("You can use the link in your email again, or call us.");
    for (const file of ["payment/received.html", "payment/cancelled.html"]) {
      const doc = load(file);
      expect(doc.querySelectorAll("h1")).toHaveLength(1);
      const main = visibleText(doc);
      expect(main).not.toMatch(/\$\s?\d/);
      expect(main.match(/[\w.+-]+@[\w-]+(?:\.[\w-]+)+/g) ?? []).toEqual([]);
      const tels = [...doc.querySelectorAll('a[href^="tel:"]')].map((a) => a.getAttribute("href"));
      expect(tels.length).toBeGreaterThan(0);
      for (const tel of tels) expect(tel).toBe(siteConfig.phoneHref);
    }
  });

  it("keeps search engines away from the pay links and the pages after a payment", () => {
    const robots = readFileSync(join(APP_DIR, "robots.txt.body"), "utf8");
    for (const path of ["/account", "/facility", "/payment", "/pay"]) {
      expect(robots).toMatch(new RegExp(`^Disallow: ${path}$`, "m"));
    }
  });
});

describe("terms and how it works", () => {
  it("state the refund rule on the Terms page, still marked as a draft", () => {
    const terms = visibleText(load("terms.html")).replace(/\s+/g, " ");
    expect(terms).toContain("Cancellations and refunds");
    expect(terms).toContain("at least 24 hours before");
    expect(terms).toContain("pending legal review");
    expect(terms).not.toMatch(/\$\s?\d/);
  });

  it("tell the customer they can pay with the link in the email or call, without any price", () => {
    const how = visibleText(load("how-it-works.html")).replace(/\s+/g, " ");
    expect(how).toContain("secure link in the email");
    expect(how).not.toMatch(/\$\s?\d/);
  });
});
