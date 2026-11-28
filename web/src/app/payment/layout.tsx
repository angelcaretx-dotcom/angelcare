import type { Metadata } from "next";
import { type ReactNode } from "react";
import { Container } from "@/components/Container";

// Where a customer lands after the card payment page (ADR 0050). The two
// pages say the same thing to everyone and show nothing about a booking,
// but they are only reached from a payment: never indexed, never in the
// sitemap. There is deliberately no page at /payment itself.
export const metadata: Metadata = {
  robots: { index: false, follow: false },
};

export default function PaymentLayout({ children }: { children: ReactNode }) {
  return <Container className="py-16 sm:py-24">{children}</Container>;
}
