import type { Metadata } from "next";
import { siteConfig } from "@/lib/site-config";

export const metadata: Metadata = {
  title: "Payment received",
  description: `Your payment to ${siteConfig.name} was received.`,
};

/**
 * The same words for everyone: this page is told nothing about the
 * payment, so it shows no amount, no reference and no trip details. The
 * email "We received your payment" carries those (ADR 0050).
 */
export default function Page() {
  return (
    <div className="max-w-2xl">
      <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">Thank you</h1>
      <p className="mt-4 text-lg text-foreground/80">
        We received your payment. We will schedule your ride and confirm it
        by email.
      </p>
      <p className="mt-6 text-foreground/70">
        Questions? Call us at{" "}
        <a href={siteConfig.phoneHref} className="font-semibold text-brand-blue-dark hover:underline">
          {siteConfig.phone}
        </a>{" "}
        and give us the reference number from your email.
      </p>
    </div>
  );
}
