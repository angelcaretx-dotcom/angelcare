import type { Metadata } from "next";
import { siteConfig } from "@/lib/site-config";

export const metadata: Metadata = {
  title: "No payment taken",
  description: `No payment was taken for your ${siteConfig.name} booking.`,
};

/**
 * Shown when the customer leaves the card payment page without paying, or
 * when a payment could not be found (ADR 0050). The same words for
 * everyone; nothing about a booking is shown.
 */
export default function Page() {
  return (
    <div className="max-w-2xl">
      <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">No payment was taken</h1>
      <p className="mt-4 text-lg text-foreground/80">
        You can use the link in your email again, or call us.
      </p>
      <p className="mt-6 text-foreground/70">
        Our number is{" "}
        <a href={siteConfig.phoneHref} className="font-semibold text-brand-blue-dark hover:underline">
          {siteConfig.phone}
        </a>
        . Please have the reference number from your email ready.
      </p>
    </div>
  );
}
