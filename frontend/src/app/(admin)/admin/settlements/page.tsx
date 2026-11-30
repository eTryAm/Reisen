"use client";

import * as React from "react";
import {
  CheckCircle2,
  Eye,
  QrCode,
  RefreshCw,
  Save,
  ShieldCheck,
  Upload,
  Wallet,
  XCircle,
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
import { Modal } from "@/components/ui/Modal";
import {
  useAdminDispatchQR,
  useApproveWeeklyDispatch,
  useCaptainDues,
  useGenerateSettlement,
  useMarkSettlementPaid,
  useRejectWeeklyDispatch,
  useSettlements,
  useUpdateAdminDispatchQR,
  useWeeklyDispatches,
} from "@/hooks/usePlatform";
import { CaptainDueItem, SettlementItem, WeeklyDispatchItem } from "@/types";
import { formatINR } from "@/lib/utils";

export default function AdminSettlementsPage() {
  const [statusFilter, setStatusFilter] = React.useState("all");
  const [page, setPage] = React.useState(1);

  const [dispatchFilter, setDispatchFilter] = React.useState("submitted");
  const [dispatchPage, setDispatchPage] = React.useState(1);

  const duesQuery = useCaptainDues();
  const settlementsQuery = useSettlements(page, 20, statusFilter);
  const qrQuery = useAdminDispatchQR();
  const dispatchesQuery = useWeeklyDispatches(dispatchPage, 20, dispatchFilter);

  const updateQr = useUpdateAdminDispatchQR();
  const approveDispatch = useApproveWeeklyDispatch();
  const rejectDispatch = useRejectWeeklyDispatch();
  const generateSettlement = useGenerateSettlement();
  const markPaid = useMarkSettlementPaid();

  // Admin QR setup form state
  const [upiId, setUpiId] = React.useState("");
  const [payeeName, setPayeeName] = React.useState("");
  const [paymentNote, setPaymentNote] = React.useState("");
  const [qrFile, setQrFile] = React.useState<File | null>(null);
  const [qrPreview, setQrPreview] = React.useState<string | null>(null);
  const [clearQrImage, setClearQrImage] = React.useState(false);
  const qrInputRef = React.useRef<HTMLInputElement | null>(null);

  React.useEffect(() => {
    const q = qrQuery.data;
    if (!q) return;
    setUpiId(q.upi_id || "");
    setPayeeName(q.payee_name || "");
    setPaymentNote(q.payment_note || "");
  }, [qrQuery.data]);

  // Approve / Reject Dispatch Modals
  const [approveTarget, setApproveTarget] = React.useState<WeeklyDispatchItem | null>(null);
  const [approveNote, setApproveNote] = React.useState("");
  const [rejectTarget, setRejectTarget] = React.useState<WeeklyDispatchItem | null>(null);
  const [rejectReason, setRejectReason] = React.useState("");
  const [proofModalItem, setProofModalItem] = React.useState<WeeklyDispatchItem | null>(null);

  // Generate Settlement Modal
  const [genTarget, setGenTarget] = React.useState<CaptainDueItem | null>(null);
  const [adjustmentsInr, setAdjustmentsInr] = React.useState("0");
  const [notes, setNotes] = React.useState("");

  // Mark Paid Modal
  const [payTarget, setPayTarget] = React.useState<SettlementItem | null>(null);
  const [payMethod, setPayMethod] = React.useState<
    "bank_transfer" | "cash" | "adjustment"
  >("bank_transfer");
  const [refNumber, setRefNumber] = React.useState("");

  const handleSaveQr = async (e: React.FormEvent) => {
    e.preventDefault();
    await updateQr.mutateAsync({
      upiId: upiId.trim(),
      payeeName: payeeName.trim(),
      paymentNote: paymentNote.trim(),
      clearQrImage,
      qrFile,
    });
    setQrFile(null);
    setQrPreview(null);
    setClearQrImage(false);
    if (qrInputRef.current) qrInputRef.current.value = "";
  };

  const handleQrFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] ?? null;
    setQrFile(file);
    setClearQrImage(false);
    if (file) {
      const reader = new FileReader();
      reader.onload = () => {
        if (typeof reader.result === "string") setQrPreview(reader.result);
      };
      reader.readAsDataURL(file);
    } else {
      setQrPreview(null);
    }
  };

  const handleApproveDispatch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!approveTarget) return;
    await approveDispatch.mutateAsync({
      dispatchId: approveTarget.id,
      adminNote: approveNote.trim() || undefined,
    });
    setApproveTarget(null);
    setApproveNote("");
  };

  const handleRejectDispatch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rejectTarget || rejectReason.trim().length < 3) return;
    await rejectDispatch.mutateAsync({
      dispatchId: rejectTarget.id,
      rejectionReason: rejectReason.trim(),
    });
    setRejectTarget(null);
    setRejectReason("");
  };

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!genTarget) return;
    await generateSettlement.mutateAsync({
      captain_id: genTarget.captain_id,
      adjustments_paise: Math.round(Number(adjustmentsInr || 0) * 100),
      notes: notes.trim() || undefined,
    });
    setGenTarget(null);
    setAdjustmentsInr("0");
    setNotes("");
  };

  const handleMarkPaid = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!payTarget) return;
    await markPaid.mutateAsync({
      settlementId: payTarget.id,
      payment_method: payMethod,
      reference_number: refNumber.trim() || undefined,
    });
    setPayTarget(null);
    setRefNumber("");
  };

  const activeQrPreview = clearQrImage ? null : qrPreview || qrQuery.data?.qr_image_data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">
            Captain Dues &amp; Weekly QR Settlements
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Display your commission UPI QR for captains, approve weekly dispatch payments, and manage settlements.
          </p>
        </div>

        <Button
          size="sm"
          variant="outline"
          onClick={() => {
            duesQuery.refetch();
            settlementsQuery.refetch();
            dispatchesQuery.refetch();
            qrQuery.refetch();
          }}
          leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
        >
          Refresh
        </Button>
      </div>

      {/* 1. Admin Commission QR Configuration */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="flex items-center gap-2 text-lg">
                <QrCode className="h-5 w-5 text-brand-500" />
                Weekly Commission Payment QR Setup
              </CardTitle>
              <CardDescription>
                Captains see this QR &amp; UPI ID in their Earnings portal to pay weekly commission without Razorpay.
              </CardDescription>
            </div>
            {qrQuery.data?.qr_configured ? (
              <Badge variant="success">QR / UPI Active</Badge>
            ) : (
              <Badge variant="warning">Not Configured</Badge>
            )}
          </div>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSaveQr} className="grid gap-6 lg:grid-cols-3">
            <div className="flex flex-col items-center justify-center rounded-2xl border border-surface-border bg-surface-secondary p-4 text-center">
              {activeQrPreview ? (
                <div className="rounded-xl border border-surface-border bg-white p-2 shadow-sm">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={activeQrPreview}
                    alt="Admin Commission QR Preview"
                    className="h-44 w-44 object-contain"
                  />
                </div>
              ) : (
                <div className="flex h-44 w-44 flex-col items-center justify-center rounded-xl border border-dashed border-surface-border bg-white px-4 text-xs text-text-muted">
                  <QrCode className="mb-2 h-8 w-8 text-text-muted" />
                  No QR Image Uploaded
                </div>
              )}

              <div className="mt-3 flex flex-wrap items-center justify-center gap-2">
                <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-brand-200 bg-brand-50 px-3 py-1.5 text-xs font-semibold text-brand-700 hover:bg-brand-100">
                  <Upload className="h-3.5 w-3.5" />
                  {activeQrPreview ? "Change QR" : "Upload QR Image"}
                  <input
                    ref={qrInputRef}
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    className="sr-only"
                    onChange={handleQrFileChange}
                  />
                </label>

                {qrQuery.data?.qr_image_data && !clearQrImage && (
                  <button
                    type="button"
                    onClick={() => {
                      setClearQrImage(true);
                      setQrFile(null);
                      setQrPreview(null);
                    }}
                    className="rounded-lg border border-red-200 px-2.5 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50"
                  >
                    Remove Image
                  </button>
                )}
              </div>
              <p className="mt-2 text-[11px] text-text-muted">
                PNG / JPG / WEBP up to 1.5 MB (persists in PostgreSQL)
              </p>
            </div>

            <div className="space-y-4 lg:col-span-2">
              <div className="grid gap-4 sm:grid-cols-2">
                <Input
                  label="Admin UPI ID (Optional if QR uploaded)"
                  placeholder="reisen@okaxis"
                  value={upiId}
                  onChange={(e) => setUpiId(e.target.value)}
                />
                <Input
                  label="Payee / Merchant Display Name"
                  placeholder="Reisen Mobility"
                  value={payeeName}
                  onChange={(e) => setPayeeName(e.target.value)}
                />
              </div>

              <div className="space-y-1.5">
                <label className="block text-sm font-medium text-text-primary">
                  Payment Instructions Shown to Captains
                </label>
                <textarea
                  rows={2}
                  value={paymentNote}
                  onChange={(e) => setPaymentNote(e.target.value)}
                  placeholder="Pay weekly commission via PhonePe/GPay QR, tick Paid & enter your 12-digit UTR for approval."
                  className="w-full rounded-lg border border-surface-border bg-white px-3 py-2 text-sm text-text-primary focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
                />
              </div>

              <div className="flex justify-end">
                <Button type="submit" isLoading={updateQr.isPending} leftIcon={<Save className="h-4 w-4" />}>
                  Save Commission QR Settings
                </Button>
              </div>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* 2. Weekly Captain QR Dispatch Approvals Queue */}
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
          <div>
            <CardTitle className="flex items-center gap-2 text-lg">
              <ShieldCheck className="h-5 w-5 text-brand-500" />
              Weekly Captain Dispatch Approvals
            </CardTitle>
            <CardDescription>
              Verify Captain UTR / receipt against your bank/UPI app and approve to mark this week&apos;s dispatch done.
            </CardDescription>
          </div>
          <select
            value={dispatchFilter}
            onChange={(e) => {
              setDispatchFilter(e.target.value);
              setDispatchPage(1);
            }}
            aria-label="Filter weekly dispatches"
            className="h-9 rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
          >
            <option value="submitted">Pending Verification</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
            <option value="all">All Submissions</option>
          </select>
        </CardHeader>
        <CardContent className="p-0">
          {dispatchesQuery.isLoading ? (
            <div className="py-8">
              <LoadingSpinner label="Loading weekly dispatches..." />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-y border-surface-border bg-surface-secondary text-xs uppercase text-text-secondary">
                  <tr>
                    <th className="px-5 py-3 font-semibold">Captain</th>
                    <th className="px-5 py-3 font-semibold">Week</th>
                    <th className="px-5 py-3 font-semibold">UTR Reference</th>
                    <th className="px-5 py-3 text-right font-semibold">Amount</th>
                    <th className="px-5 py-3 font-semibold">Proof</th>
                    <th className="px-5 py-3 font-semibold">Status</th>
                    <th className="px-5 py-3 text-right font-semibold">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-surface-border">
                  {(dispatchesQuery.data?.items ?? []).map((item) => (
                    <tr key={item.id}>
                      <td className="px-5 py-3.5">
                        <p className="font-semibold text-text-primary">
                          {item.captain_name || "Captain"}
                        </p>
                        <p className="text-xs text-text-muted">
                          {item.captain_mobile || "—"} {item.city_name ? `• ${item.city_name}` : ""}
                        </p>
                      </td>
                      <td className="px-5 py-3.5 text-xs text-text-secondary">
                        <p className="font-medium text-text-primary">{item.week_label}</p>
                        <p>{item.week_key}</p>
                      </td>
                      <td className="px-5 py-3.5">
                        <p className="font-mono text-xs font-bold text-text-primary">
                          {item.utr_reference}
                        </p>
                        {item.captain_note && (
                          <p className="text-xs text-text-muted">{item.captain_note}</p>
                        )}
                      </td>
                      <td className="px-5 py-3.5 text-right font-bold text-text-primary">
                        {formatINR(item.amount_paise)}
                      </td>
                      <td className="px-5 py-3.5">
                        {item.has_proof_image && item.proof_image_data ? (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => setProofModalItem(item)}
                            leftIcon={<Eye className="h-3.5 w-3.5" />}
                          >
                            View
                          </Button>
                        ) : (
                          <span className="text-xs text-text-muted">No screenshot</span>
                        )}
                      </td>
                      <td className="px-5 py-3.5">
                        <Badge
                          variant={
                            item.status === "approved"
                              ? "success"
                              : item.status === "rejected"
                                ? "error"
                                : "warning"
                          }
                        >
                          {item.status}
                        </Badge>
                      </td>
                      <td className="px-5 py-3.5 text-right">
                        {item.status === "submitted" ? (
                          <div className="inline-flex items-center gap-2">
                            <Button
                              size="sm"
                              onClick={() => setApproveTarget(item)}
                              leftIcon={<CheckCircle2 className="h-3.5 w-3.5" />}
                            >
                              Approve
                            </Button>
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => setRejectTarget(item)}
                              leftIcon={<XCircle className="h-3.5 w-3.5 text-red-600" />}
                            >
                              Reject
                            </Button>
                          </div>
                        ) : (
                          <span className="text-xs text-text-muted">
                            {item.reviewed_at
                              ? new Date(item.reviewed_at).toLocaleDateString("en-IN")
                              : "Reviewed"}
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                  {(dispatchesQuery.data?.items ?? []).length === 0 && (
                    <tr>
                      <td
                        colSpan={7}
                        className="px-5 py-8 text-center text-sm text-text-muted"
                      >
                        No {dispatchFilter === "all" ? "" : dispatchFilter} weekly dispatch submissions.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Captain Dues Table */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-lg">
            <Wallet className="h-5 w-5 text-brand-500" />
            Captain Outstanding Dues
          </CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          {duesQuery.isLoading ? (
            <div className="py-8">
              <LoadingSpinner label="Loading captain dues..." />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-y border-surface-border bg-surface-secondary text-xs uppercase text-text-secondary">
                  <tr>
                    <th className="px-5 py-3 font-semibold">Captain</th>
                    <th className="px-5 py-3 font-semibold">City</th>
                    <th className="px-5 py-3 font-semibold">Rides</th>
                    <th className="px-5 py-3 text-right font-semibold">
                      Total Earnings
                    </th>
                    <th className="px-5 py-3 text-right font-semibold">
                      Outstanding Dues
                    </th>
                    <th className="px-5 py-3 text-right font-semibold">
                      Action
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-surface-border">
                  {(duesQuery.data ?? []).map((item) => (
                    <tr key={item.captain_id}>
                      <td className="px-5 py-3.5">
                        <p className="font-semibold text-text-primary">
                          {item.full_name || "Captain"}
                        </p>
                        <p className="text-xs text-text-muted">
                          {item.mobile_number}
                        </p>
                      </td>
                      <td className="px-5 py-3.5 text-text-secondary">
                        {item.city_name || "—"}
                      </td>
                      <td className="px-5 py-3.5">{item.total_rides}</td>
                      <td className="px-5 py-3.5 text-right font-medium">
                        {formatINR(item.total_earnings_paise)}
                      </td>
                      <td className="px-5 py-3.5 text-right font-bold text-amber-600">
                        {formatINR(item.outstanding_dues_paise)}
                      </td>
                      <td className="px-5 py-3.5 text-right">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => setGenTarget(item)}
                        >
                          Generate Settlement
                        </Button>
                      </td>
                    </tr>
                  ))}
                  {(duesQuery.data ?? []).length === 0 && (
                    <tr>
                      <td
                        colSpan={6}
                        className="px-5 py-8 text-center text-sm text-text-muted"
                      >
                        No captains with balances found.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Settlements History Table */}
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
          <CardTitle className="text-lg">Settlements History</CardTitle>
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            aria-label="Filter settlements by status"
            className="h-9 rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
          >
            <option value="all">All Statuses</option>
            <option value="pending">Pending</option>
            <option value="paid">Paid</option>
          </select>
        </CardHeader>
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-y border-surface-border bg-surface-secondary text-xs uppercase text-text-secondary">
                <tr>
                  <th className="px-5 py-3 font-semibold">Captain</th>
                  <th className="px-5 py-3 font-semibold">Rides</th>
                  <th className="px-5 py-3 text-right font-semibold">
                    Commission
                  </th>
                  <th className="px-5 py-3 text-right font-semibold">
                    Net Payable
                  </th>
                  <th className="px-5 py-3 font-semibold">Status</th>
                  <th className="px-5 py-3 text-right font-semibold">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-surface-border">
                {(settlementsQuery.data?.items ?? []).map((s) => (
                  <tr key={s.id}>
                    <td className="px-5 py-3.5">
                      <p className="font-semibold text-text-primary">
                        {s.captain_name || s.captain_id.slice(0, 8)}
                      </p>
                      <p className="text-xs text-text-muted">
                        {s.captain_mobile}
                      </p>
                    </td>
                    <td className="px-5 py-3.5">{s.total_rides}</td>
                    <td className="px-5 py-3.5 text-right">
                      {formatINR(s.total_commission_paise)}
                    </td>
                    <td className="px-5 py-3.5 text-right font-bold">
                      {formatINR(s.net_payable_paise)}
                    </td>
                    <td className="px-5 py-3.5">
                      <Badge
                        variant={s.status === "paid" ? "success" : "warning"}
                      >
                        {s.status}
                      </Badge>
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      {s.status !== "paid" ? (
                        <Button
                          size="sm"
                          onClick={() => setPayTarget(s)}
                          leftIcon={<CheckCircle2 className="h-3.5 w-3.5" />}
                        >
                          Mark Paid
                        </Button>
                      ) : (
                        <span className="text-xs text-text-muted">
                          {s.settled_at
                            ? new Date(s.settled_at).toLocaleDateString("en-IN")
                            : "Settled"}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
                {(settlementsQuery.data?.items ?? []).length === 0 && (
                  <tr>
                    <td
                      colSpan={6}
                      className="px-5 py-8 text-center text-sm text-text-muted"
                    >
                      No settlements generated yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      {/* Approve Weekly Dispatch Modal */}
      <Modal
        open={!!approveTarget}
        onOpenChange={(open) => !open && setApproveTarget(null)}
        title="Approve Weekly QR Payment"
        description={
          approveTarget
            ? `Verify UTR ${approveTarget.utr_reference} for ${
                approveTarget.captain_name || "Captain"
              } (${formatINR(approveTarget.amount_paise)})`
            : undefined
        }
      >
        <form onSubmit={handleApproveDispatch} className="space-y-4">
          <p className="rounded-lg bg-emerald-50 p-3 text-xs leading-relaxed text-emerald-900">
            Approving creates a verified Settlement + Payment record, credits the Captain&apos;s Financial Ledger, reduces outstanding dues by{" "}
            <strong>{approveTarget ? formatINR(approveTarget.amount_paise) : "₹0"}</strong>, and marks the Captain&apos;s weekly dispatch <strong>Done</strong>.
          </p>
          <Input
            label="Admin Verification Note (Optional)"
            placeholder="Verified in HDFC / PhonePe Business statement"
            value={approveNote}
            onChange={(e) => setApproveNote(e.target.value)}
          />
          <div className="flex justify-end gap-3">
            <Button
              type="button"
              variant="outline"
              onClick={() => setApproveTarget(null)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={approveDispatch.isPending}>
              Approve &amp; Mark Done
            </Button>
          </div>
        </form>
      </Modal>

      {/* Reject Weekly Dispatch Modal */}
      <Modal
        open={!!rejectTarget}
        onOpenChange={(open) => !open && setRejectTarget(null)}
        title="Reject Weekly Dispatch Submission"
        description={
          rejectTarget
            ? `${rejectTarget.captain_name || "Captain"} • UTR ${rejectTarget.utr_reference}`
            : undefined
        }
      >
        <form onSubmit={handleRejectDispatch} className="space-y-4">
          <Input
            label="Rejection Reason"
            placeholder="UTR not found in bank statement / amount mismatch"
            value={rejectReason}
            onChange={(e) => setRejectReason(e.target.value)}
            required
          />
          <div className="flex justify-end gap-3">
            <Button
              type="button"
              variant="outline"
              onClick={() => setRejectTarget(null)}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              variant="destructive"
              disabled={rejectReason.trim().length < 3}
              isLoading={rejectDispatch.isPending}
            >
              Confirm Reject
            </Button>
          </div>
        </form>
      </Modal>

      {/* Proof Screenshot Viewer Modal */}
      <Modal
        open={!!proofModalItem}
        onOpenChange={(open) => !open && setProofModalItem(null)}
        title="Payment Screenshot Proof"
        description={
          proofModalItem
            ? `UTR ${proofModalItem.utr_reference} • ${formatINR(proofModalItem.amount_paise)}`
            : undefined
        }
      >
        {proofModalItem?.proof_image_data && (
          <div className="flex justify-center rounded-xl border border-surface-border bg-surface-secondary p-3">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={proofModalItem.proof_image_data}
              alt="Captain payment receipt screenshot"
              className="max-h-96 rounded-lg object-contain"
            />
          </div>
        )}
      </Modal>

      {/* Generate Settlement Modal */}
      <Modal
        open={!!genTarget}
        onOpenChange={(open) => !open && setGenTarget(null)}
        title="Generate Settlement"
        description={
          genTarget
            ? `${genTarget.full_name} • Current Dues: ${formatINR(
                genTarget.outstanding_dues_paise
              )}`
            : undefined
        }
      >
        <form onSubmit={handleGenerate} className="space-y-4">
          <Input
            label="Adjustments (₹, optional)"
            type="number"
            step="1"
            value={adjustmentsInr}
            onChange={(e) => setAdjustmentsInr(e.target.value)}
          />
          <Input
            label="Notes (optional)"
            placeholder="Weekly settlement batch"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
          <div className="flex justify-end gap-3">
            <Button
              type="button"
              variant="outline"
              onClick={() => setGenTarget(null)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={generateSettlement.isPending}>
              Create Settlement
            </Button>
          </div>
        </form>
      </Modal>

      {/* Mark Paid Modal */}
      <Modal
        open={!!payTarget}
        onOpenChange={(open) => !open && setPayTarget(null)}
        title="Confirm Settlement Payment"
        description={
          payTarget
            ? `Record payment of ${formatINR(payTarget.net_payable_paise)} for ${
                payTarget.captain_name || "Captain"
              }`
            : undefined
        }
      >
        <form onSubmit={handleMarkPaid} className="space-y-4">
          <div className="space-y-1.5">
            <label className="block text-sm font-medium text-text-primary">
              Payment Method
            </label>
            <select
              value={payMethod}
              onChange={(e) => setPayMethod(e.target.value as typeof payMethod)}
              className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
            >
              <option value="bank_transfer">Bank Transfer / UPI</option>
              <option value="cash">Cash Counter</option>
              <option value="adjustment">Ledger Adjustment</option>
            </select>
          </div>
          <Input
            label="Reference / UTR Number"
            placeholder="UTR202611250091"
            value={refNumber}
            onChange={(e) => setRefNumber(e.target.value)}
          />
          <div className="flex justify-end gap-3">
            <Button
              type="button"
              variant="outline"
              onClick={() => setPayTarget(null)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={markPaid.isPending}>
              Confirm Paid
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
