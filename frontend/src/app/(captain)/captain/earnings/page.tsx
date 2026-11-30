"use client";

import * as React from "react";
import {
  AlertCircle,
  AlertTriangle,
  Check,
  CheckCircle2,
  Clock,
  Copy,
  ExternalLink,
  IndianRupee,
  QrCode,
  RefreshCw,
  ShieldCheck,
  TrendingUp,
  Upload,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import {
  useCaptainEarnings,
  useCaptainWeeklyDispatch,
  useSubmitCaptainWeeklyDispatch,
} from "@/hooks/useCaptain";
import { formatINR } from "@/lib/utils";
import { toast } from "@/components/ui/Toast";

export default function CaptainEarningsPage() {
  const earningsQuery = useCaptainEarnings();
  const dispatchQuery = useCaptainWeeklyDispatch();
  const submitDispatch = useSubmitCaptainWeeklyDispatch();

  const [paidConfirmed, setPaidConfirmed] = React.useState(false);
  const [utrReference, setUtrReference] = React.useState("");
  const [captainNote, setCaptainNote] = React.useState("");
  const [proofFile, setProofFile] = React.useState<File | null>(null);
  const [copiedUpi, setCopiedUpi] = React.useState(false);

  const fileInputRef = React.useRef<HTMLInputElement | null>(null);

  if (earningsQuery.isLoading) {
    return (
      <div className="py-16">
        <LoadingSpinner label="Loading earnings..." />
      </div>
    );
  }

  if (earningsQuery.isError) {
    return (
      <Card className="mx-auto max-w-3xl border-red-200 bg-red-50/40">
        <CardContent className="flex flex-col items-center gap-3 py-12 text-center">
          <AlertTriangle className="h-8 w-8 text-status-error" />
          <p className="text-sm font-semibold text-text-primary">
            {extractApiErrorMessage(earningsQuery.error)}
          </p>
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              earningsQuery.refetch();
              dispatchQuery.refetch();
            }}
            leftIcon={<RefreshCw className="h-4 w-4" />}
          >
            Retry
          </Button>
        </CardContent>
      </Card>
    );
  }

  const summary = earningsQuery.data ?? {
    total_earned_paise: 0,
    month_earned_paise: 0,
    week_earned_paise: 0,
    today_earned_paise: 0,
    outstanding_dues_paise: 0,
    today_rides_count: 0,
    today_hours_online: 0,
    recent_collections: [],
  };

  const dispatch = dispatchQuery.data;
  const effectiveDuesPaise =
    dispatch?.outstanding_dues_paise ?? summary.outstanding_dues_paise;
  const qr = dispatch?.qr_config;
  const pendingSubmission = dispatch?.pending_submission;
  const latestSubmission = dispatch?.latest_submission;

  const cards = [
    { label: "Total Earned (All Time)", value: summary.total_earned_paise },
    { label: "This Month", value: summary.month_earned_paise },
    { label: "This Week", value: summary.week_earned_paise },
    { label: "Today", value: summary.today_earned_paise },
  ];

  const collections = summary.recent_collections ?? [];

  const upiDeepLink =
    qr?.upi_id && effectiveDuesPaise > 0
      ? `upi://pay?pa=${encodeURIComponent(qr.upi_id)}&pn=${encodeURIComponent(
          qr.payee_name || "Reisen Mobility"
        )}&am=${(effectiveDuesPaise / 100).toFixed(2)}&cu=INR&tn=${encodeURIComponent(
          `Reisen Weekly Dispatch ${dispatch?.week_key || ""}`
        )}`
      : null;

  const handleCopyUpi = async () => {
    if (!qr?.upi_id) return;
    try {
      await navigator.clipboard.writeText(qr.upi_id);
      setCopiedUpi(true);
      toast.success("UPI ID copied");
      setTimeout(() => setCopiedUpi(false), 2000);
    } catch {
      toast.info("UPI ID", qr.upi_id);
    }
  };

  const handleDispatchSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!paidConfirmed || !utrReference.trim() || effectiveDuesPaise <= 0) return;

    await submitDispatch.mutateAsync({
      paidConfirmed,
      utrReference,
      expectedAmountPaise: effectiveDuesPaise,
      captainNote,
      proofFile,
    });
    setPaidConfirmed(false);
    setUtrReference("");
    setCaptainNote("");
    setProofFile(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">Earnings</h1>
          <p className="mt-1 text-sm text-text-secondary">
            Track your ride payouts, weekly platform commission dispatch, and cash ledger.
          </p>
        </div>
        <Button
          size="sm"
          variant="outline"
          onClick={() => {
            earningsQuery.refetch();
            dispatchQuery.refetch();
          }}
          leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
        >
          Refresh
        </Button>
      </div>

      {/* Summary Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {cards.map((item) => (
          <Card key={item.label}>
            <CardContent className="p-5">
              <div className="flex items-center justify-between">
                <p className="text-xs font-medium text-text-secondary">
                  {item.label}
                </p>
                <IndianRupee className="h-4 w-4 text-brand-500" />
              </div>
              <p className="mt-2 text-2xl font-bold text-text-primary">
                {formatINR(item.value)}
              </p>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Weekly Commission Dispatch via Admin QR */}
      <Card className="border-surface-border shadow-card">
        <CardHeader className="border-b border-surface-border/70 pb-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle className="flex items-center gap-2 text-lg">
                <QrCode className="h-5 w-5 text-brand-500" />
                Weekly Commission Dispatch
              </CardTitle>
              <CardDescription className="mt-0.5">
                {dispatch?.week_label
                  ? `Cycle: ${dispatch.week_label} • Settle platform commission via Admin UPI QR`
                  : "Settle weekly platform commission via Admin UPI QR"}
              </CardDescription>
            </div>
            <div className="flex items-center gap-2">
              {dispatch?.dispatch_done_this_week ? (
                <Badge variant="success">This Week Dispatch Done</Badge>
              ) : pendingSubmission ? (
                <Badge variant="warning">Pending Admin Approval</Badge>
              ) : effectiveDuesPaise > 0 ? (
                <Badge variant="warning">Due: {formatINR(effectiveDuesPaise)}</Badge>
              ) : (
                <Badge variant="info">No Dues Pending</Badge>
              )}
            </div>
          </div>
        </CardHeader>

        <CardContent className="pt-5">
          {dispatchQuery.isLoading ? (
            <LoadingSpinner label="Checking weekly dispatch status..." />
          ) : dispatch?.dispatch_done_this_week ? (
            <div className="flex flex-col justify-between gap-4 rounded-2xl border border-emerald-200 bg-emerald-50 p-5 sm:flex-row sm:items-center">
              <div className="flex items-start gap-3">
                <CheckCircle2 className="mt-0.5 h-6 w-6 shrink-0 text-emerald-600" />
                <div>
                  <h3 className="text-base font-bold text-emerald-950">
                    Your this week dispatch is done
                  </h3>
                  <p className="mt-1 text-sm text-emerald-800">
                    Verified payment of{" "}
                    <span className="font-semibold">
                      {formatINR(dispatch.this_week_approved_paise)}
                    </span>{" "}
                    for <span className="font-medium">{dispatch.week_label}</span>.
                    {latestSubmission?.utr_reference && (
                      <>
                        {" "}
                        UTR:{" "}
                        <span className="font-mono font-semibold">
                          {latestSubmission.utr_reference}
                        </span>
                        .
                      </>
                    )}
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2 rounded-xl bg-white px-4 py-2 text-xs font-bold text-emerald-700 shadow-sm">
                <ShieldCheck className="h-4 w-4" />
                Verified &amp; Settled
              </div>
            </div>
          ) : pendingSubmission ? (
            <div className="rounded-2xl border border-amber-200 bg-amber-50 p-5">
              <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
                <div className="flex items-start gap-3">
                  <Clock className="mt-0.5 h-6 w-6 shrink-0 text-amber-600" />
                  <div>
                    <h3 className="text-base font-bold text-amber-950">
                      Payment Submitted — Awaiting Admin Approval
                    </h3>
                    <p className="mt-1 text-sm text-amber-900">
                      Amount:{" "}
                      <span className="font-bold">
                        {formatINR(pendingSubmission.amount_paise)}
                      </span>{" "}
                      • UTR:{" "}
                      <span className="font-mono font-bold">
                        {pendingSubmission.utr_reference}
                      </span>
                    </p>
                    <p className="mt-1 text-xs text-amber-800">
                      Submitted on{" "}
                      {new Date(pendingSubmission.submitted_at).toLocaleString("en-IN", {
                        day: "numeric",
                        month: "short",
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                      . Once verified by Admin, your dues will clear automatically and this week&apos;s dispatch will be marked done.
                    </p>
                  </div>
                </div>
                <Badge variant="warning">Pending Verification</Badge>
              </div>
            </div>
          ) : effectiveDuesPaise <= 0 ? (
            <div className="flex flex-col justify-between gap-4 rounded-2xl border border-surface-border bg-surface-secondary p-5 sm:flex-row sm:items-center">
              <div className="flex items-start gap-3">
                <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
                <div>
                  <h3 className="text-sm font-semibold text-text-primary">
                    ₹0 Outstanding Commission Dues
                  </h3>
                  <p className="mt-0.5 text-xs text-text-secondary">
                    You have no pending platform commission to settle right now.
                  </p>
                </div>
              </div>
              <p className="text-xl font-extrabold text-text-primary">₹0.00</p>
            </div>
          ) : (
            <div className="space-y-5">
              {latestSubmission?.status === "rejected" && (
                <div className="flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900">
                  <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-red-600" />
                  <div>
                    <p className="font-semibold">
                      Previous submission rejected (UTR:{" "}
                      <span className="font-mono">{latestSubmission.utr_reference}</span>)
                    </p>
                    <p className="mt-0.5 text-xs text-red-800">
                      Reason: {latestSubmission.rejection_reason || "Could not verify transaction."}
                    </p>
                  </div>
                </div>
              )}

              <div className="grid gap-6 lg:grid-cols-2">
                {/* Left: Admin QR Display & UPI Copy */}
                <div className="flex flex-col items-center justify-between rounded-2xl border border-surface-border bg-surface-secondary p-5 text-center">
                  <div className="w-full space-y-1">
                    <p className="text-xs font-semibold uppercase tracking-wider text-text-muted">
                      Commission Payable
                    </p>
                    <p className="text-3xl font-extrabold text-brand-600">
                      {formatINR(effectiveDuesPaise)}
                    </p>
                    {qr?.payee_name && (
                      <p className="text-xs font-medium text-text-secondary">
                        Pay to: <span className="text-text-primary">{qr.payee_name}</span>
                      </p>
                    )}
                  </div>

                  {qr?.qr_configured ? (
                    <div className="my-4 space-y-3">
                      {qr.qr_image_data && (
                        <div className="mx-auto inline-flex rounded-2xl border border-surface-border bg-white p-3 shadow-sm">
                          {/* eslint-disable-next-line @next/next/no-img-element */}
                          <img
                            src={qr.qr_image_data}
                            alt="Admin Commission Payment QR Code"
                            className="h-52 w-52 object-contain"
                          />
                        </div>
                      )}

                      {qr.upi_id && (
                        <div className="flex items-center justify-center gap-2 rounded-xl border border-surface-border bg-white px-3 py-2 text-xs">
                          <span className="font-mono font-semibold text-text-primary">
                            {qr.upi_id}
                          </span>
                          <button
                            type="button"
                            onClick={handleCopyUpi}
                            className="inline-flex items-center gap-1 rounded-md bg-brand-50 px-2 py-1 font-semibold text-brand-700 hover:bg-brand-100"
                          >
                            {copiedUpi ? (
                              <>
                                <Check className="h-3 w-3" />
                                Copied
                              </>
                            ) : (
                              <>
                                <Copy className="h-3 w-3" />
                                Copy UPI
                              </>
                            )}
                          </button>
                        </div>
                      )}

                      {upiDeepLink && (
                        <a
                          href={upiDeepLink}
                          className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800"
                        >
                          Open UPI App to Pay {formatINR(effectiveDuesPaise)}
                          <ExternalLink className="h-3.5 w-3.5" />
                        </a>
                      )}
                    </div>
                  ) : (
                    <div className="my-6 rounded-xl border border-dashed border-amber-300 bg-amber-50 p-5 text-xs text-amber-900">
                      Admin has not uploaded the UPI payment QR yet. Please check back or contact support before paying.
                    </div>
                  )}

                  {qr?.payment_note && (
                    <p className="text-xs leading-relaxed text-text-secondary">
                      {qr.payment_note}
                    </p>
                  )}
                </div>

                {/* Right: Tick Paid & Enter UTR Verification Form */}
                <form
                  onSubmit={handleDispatchSubmit}
                  className="flex flex-col justify-between space-y-4 rounded-2xl border border-surface-border bg-white p-5"
                >
                  <div className="space-y-4">
                    <div>
                      <h3 className="text-base font-bold text-text-primary">
                        Confirm Your Payment
                      </h3>
                      <p className="mt-0.5 text-xs text-text-secondary">
                        After paying via QR or UPI, tick Paid below and enter the UTR/Transaction ID from your payment app.
                      </p>
                    </div>

                    <label className="flex cursor-pointer items-start gap-3 rounded-xl border border-brand-200 bg-brand-50/60 p-3.5 text-sm font-medium text-text-primary">
                      <input
                        type="checkbox"
                        checked={paidConfirmed}
                        onChange={(e) => setPaidConfirmed(e.target.checked)}
                        className="mt-0.5 h-4 w-4 rounded border-brand-400 text-brand-500 focus:ring-brand-500"
                        required
                      />
                      <span>
                        I have paid{" "}
                        <strong className="text-brand-700">
                          {formatINR(effectiveDuesPaise)}
                        </strong>{" "}
                        to the displayed Admin QR / UPI ID.
                      </span>
                    </label>

                    <div className="space-y-1">
                      <Input
                        label="UTR / UPI Transaction Reference ID"
                        placeholder="e.g. 432198765432"
                        value={utrReference}
                        onChange={(e) => setUtrReference(e.target.value.toUpperCase())}
                        required
                      />
                      <p className="text-[11px] text-text-muted">
                        6–64 alphanumeric characters shown in GPay, PhonePe, Paytm, or BHIM receipt
                      </p>
                    </div>

                    <div className="space-y-1.5">
                      <label className="block text-sm font-medium text-text-primary">
                        Payment Screenshot (Optional)
                      </label>
                      <label className="flex cursor-pointer items-center justify-between gap-2 rounded-lg border border-dashed border-surface-border bg-surface-secondary px-3 py-2.5 text-xs text-text-secondary hover:border-brand-400">
                        <span className="inline-flex items-center gap-2 truncate">
                          <Upload className="h-4 w-4 shrink-0 text-brand-500" />
                          {proofFile
                            ? proofFile.name
                            : "Attach receipt screenshot (PNG / JPG / WEBP)"}
                        </span>
                        <input
                          ref={fileInputRef}
                          type="file"
                          accept="image/png,image/jpeg,image/webp"
                          className="sr-only"
                          onChange={(e) => setProofFile(e.target.files?.[0] ?? null)}
                        />
                      </label>
                    </div>

                    <Input
                      label="Note (Optional)"
                      placeholder="Paid via PhonePe"
                      value={captainNote}
                      onChange={(e) => setCaptainNote(e.target.value)}
                    />
                  </div>

                  <Button
                    type="submit"
                    size="lg"
                    className="w-full"
                    disabled={
                      !qr?.qr_configured ||
                      !paidConfirmed ||
                      utrReference.trim().length < 6
                    }
                    isLoading={submitDispatch.isPending}
                  >
                    Mark Paid &amp; Request Admin Approval
                  </Button>
                </form>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Recent Completed Rides Table */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle className="flex items-center gap-2 text-lg">
            <TrendingUp className="h-5 w-5 text-brand-500" />
            Recent Cash Collections
          </CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-y border-surface-border bg-surface-secondary text-xs uppercase text-text-secondary">
                <tr>
                  <th className="px-6 py-3 font-semibold">Ride ID</th>
                  <th className="px-6 py-3 font-semibold">Route</th>
                  <th className="px-6 py-3 font-semibold">Collected</th>
                  <th className="px-6 py-3 text-right font-semibold">Fare</th>
                  <th className="px-6 py-3 text-right font-semibold">
                    Commission
                  </th>
                  <th className="px-6 py-3 text-right font-semibold">
                    Net Earning
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-surface-border">
                {collections.map((row) => (
                  <tr
                    key={row.ride_id}
                    className="hover:bg-surface-secondary/50"
                  >
                    <td className="px-6 py-4 font-mono text-xs font-semibold text-text-primary">
                      {row.ride_id.slice(0, 8)}
                    </td>
                    <td className="px-6 py-4 font-medium text-text-primary">
                      {row.pickup_address && row.destination_address
                        ? `${row.pickup_address} → ${row.destination_address}`
                        : "Completed Trip"}
                    </td>
                    <td className="px-6 py-4 text-text-secondary">
                      {new Date(row.collected_at).toLocaleString("en-IN", {
                        day: "numeric",
                        month: "short",
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </td>
                    <td className="px-6 py-4 text-right font-medium">
                      {formatINR(row.total_fare_paise)}
                    </td>
                    <td className="px-6 py-4 text-right text-status-error">
                      -{formatINR(row.commission_paise)}
                    </td>
                    <td className="px-6 py-4 text-right font-bold text-status-success">
                      {formatINR(row.captain_earning_paise)}
                    </td>
                  </tr>
                ))}
                {collections.length === 0 && (
                  <tr>
                    <td
                      colSpan={6}
                      className="px-6 py-10 text-center text-sm text-text-muted"
                    >
                      No completed ride collections yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      {/* Weekly Dispatch History */}
      {(dispatch?.recent_dispatches?.length ?? 0) > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-lg">
              <ShieldCheck className="h-5 w-5 text-brand-500" />
              Weekly Dispatch History
            </CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-y border-surface-border bg-surface-secondary text-xs uppercase text-text-secondary">
                  <tr>
                    <th className="px-6 py-3 font-semibold">Week</th>
                    <th className="px-6 py-3 font-semibold">UTR Reference</th>
                    <th className="px-6 py-3 font-semibold">Submitted</th>
                    <th className="px-6 py-3 text-right font-semibold">Amount</th>
                    <th className="px-6 py-3 font-semibold">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-surface-border">
                  {(dispatch?.recent_dispatches ?? []).map((item) => (
                    <tr key={item.id}>
                      <td className="px-6 py-3.5 font-medium text-text-primary">
                        <p>{item.week_label}</p>
                        {item.rejection_reason && (
                          <p className="text-xs text-red-600">{item.rejection_reason}</p>
                        )}
                      </td>
                      <td className="px-6 py-3.5 font-mono text-xs text-text-secondary">
                        {item.utr_reference}
                      </td>
                      <td className="px-6 py-3.5 text-xs text-text-secondary">
                        {new Date(item.submitted_at).toLocaleDateString("en-IN", {
                          day: "numeric",
                          month: "short",
                          year: "numeric",
                        })}
                      </td>
                      <td className="px-6 py-3.5 text-right font-bold">
                        {formatINR(item.amount_paise)}
                      </td>
                      <td className="px-6 py-3.5">
                        <Badge
                          variant={
                            item.status === "approved"
                              ? "success"
                              : item.status === "rejected"
                                ? "error"
                                : "warning"
                          }
                        >
                          {item.status === "approved"
                            ? "Dispatch Done"
                            : item.status === "rejected"
                              ? "Rejected"
                              : "Pending Approval"}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
