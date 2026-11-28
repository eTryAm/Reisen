import Link from "next/link";
import { ArrowLeft, FileText } from "lucide-react";

export default function TermsOfServicePage() {
  return (
    <div className="min-h-screen bg-surface-secondary px-4 py-12">
      <div className="mx-auto max-w-3xl rounded-2xl border border-surface-border bg-white p-8 shadow-sm">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-text-secondary hover:text-brand-600"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Reisen
        </Link>

        <div className="mt-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
            <FileText className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-text-primary">Terms of Service</h1>
            <p className="text-xs text-text-muted">Reisen Bike Ride Platform</p>
          </div>
        </div>

        <div className="mt-6 space-y-4 text-sm leading-relaxed text-text-secondary">
          <p>
            By signing in or booking two-wheeler rides on Reisen, you agree to
            provide accurate contact information, follow local road safety rules
            (including wearing the complimentary helmet), and respect Captains
            and fellow riders.
          </p>
          <h2 className="text-base font-semibold text-text-primary">
            1. Accounts &amp; Captains
          </h2>
          <p>
            Captains must submit valid two-wheeler details and driving licence
            documentation and obtain Administrator approval before accepting rides.
          </p>
          <h2 className="text-base font-semibold text-text-primary">
            2. Fares &amp; Cancellations
          </h2>
          <p>
            Upfront fare estimates are shown prior to booking. Final fares
            reflect actual completed trip distance and active city fare policies.
          </p>
        </div>
      </div>
    </div>
  );
}
