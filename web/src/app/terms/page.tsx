import Link from "next/link";
import type { Metadata } from "next";
import { Container } from "@/components/Container";
import { siteConfig } from "@/lib/site-config";

export const metadata: Metadata = {
  title: "Terms of Use",
  description: `Terms of use for the ${siteConfig.name} website.`,
};

export default function TermsPage() {
  return (
    <Container className="py-16 sm:py-24">
      <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">
        Terms of Use
      </h1>

      <div className="mt-4 max-w-2xl rounded-lg border border-amber-500/40 bg-amber-50 p-4 text-sm text-amber-900">
        <strong>Draft — pending legal review.</strong> This page has not been
        reviewed by an attorney and should not be treated as a final,
        binding agreement until it is. It states how cancellations and
        refunds work for a ride paid online. It does not contain prices or
        service-level terms: each trip is priced on its own details, and
        the price is sent by email.
      </div>

      <div className="mt-8 max-w-2xl space-y-6 text-foreground/80">
        <section>
          <h2 className="text-lg font-semibold text-foreground">
            Use of this website
          </h2>
          <p className="mt-2">
            This website provides information about {siteConfig.name} and a
            form to request non-emergency medical transportation. Submitting
            a request through this website does not guarantee that
            transportation will be provided; all requests are subject to
            confirmation by our team.
          </p>
        </section>
        <section>
          <h2 className="text-lg font-semibold text-foreground">
            Not for emergencies
          </h2>
          <p className="mt-2">
            This website and its request form are not monitored in real
            time and must not be used for medical emergencies. If you are
            experiencing a medical emergency, call 911 immediately.
          </p>
        </section>
        <section>
          <h2 className="text-lg font-semibold text-foreground">
            Cancellations and refunds
          </h2>
          <p className="mt-2">
            These rules apply to a ride you paid for online, by card, with
            the secure link in our price email. Paying accepts the price;
            our office then schedules the ride and confirms it.
          </p>
          <ul className="mt-2 list-disc space-y-1 pl-6">
            <li>
              If you cancel at least 24 hours before your pickup time, we
              refund your payment in full.
            </li>
            <li>
              If we cannot do the ride, we refund your payment in full.
            </li>
            <li>
              There is no refund if you cancel less than 24 hours before
              your pickup time, or if you are not there when the driver
              arrives.
            </li>
          </ul>
          <p className="mt-2">
            The price you pay is final, with one exception: if your driver
            waits longer than the waiting time your price covers, the extra
            waiting is billed after the ride. If the wait is shorter, nothing
            is refunded.
          </p>
          <p className="mt-2">
            To cancel a ride, call us at {siteConfig.phone}.
          </p>
        </section>
        <section>
          <h2 className="text-lg font-semibold text-foreground">Contact</h2>
          <p className="mt-2">
            Questions about these terms can be sent through our{" "}
            <Link href="/contact" className="text-brand-teal-dark hover:underline">
              contact form
            </Link>{" "}
            or by phone at {siteConfig.phone}.
          </p>
        </section>
      </div>
    </Container>
  );
}
