"use client";

import * as React from "react";
import {
  Building2,
  CheckCircle2,
  Copy,
  Eye,
  KeyRound,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { apiClient } from "@/lib/api-client";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import {
  useAdminRentalApplications,
  useAdminRentalProviders,
  useAdminReviewApplication,
} from "@/hooks/useRentals";
import { ProviderApplicationDetail, ProviderDocument, ProviderProfile } from "@/types/rental";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "@/components/ui/Toast";

export function AdminRentalsApplicationsTab() {
  const queryClient = useQueryClient();
  const [appStatus, setAppStatus] = React.useState("");
  const [searchQ, setSearchQ] = React.useState("");
  const [provStatus, setProvStatus] = React.useState("");

  const { data: applications = [] } = useAdminRentalApplications(
    appStatus || undefined,
    searchQ || undefined
  );
  const { data: providers = [] } = useAdminRentalProviders(provStatus || undefined);
  const reviewMut = useAdminReviewApplication();

  // Review / Request Info / Reject Modal
  const [actionModal, setActionModal] = React.useState<{
    app: ProviderApplicationDetail;
    action: "under_review" | "request_info" | "reject";
  } | null>(null);
  const [actionReason, setActionReason] = React.useState("");

  // Activation Link Display Modal
  const [inviteModal, setInviteModal] = React.useState<{
    businessName: string;
    activationLink: string;
    expiresAt: string;
    emailDelivered: boolean;
    emailDetail: string;
  } | null>(null);

  // Authenticated KYC Doc Preview Modal
  const [docPreview, setDocPreview] = React.useState<{
    doc: ProviderDocument;
    objectUrl: string | null;
    loading: boolean;
    error: string | null;
  } | null>(null);

  React.useEffect(() => {
    return () => {
      if (docPreview?.objectUrl) {
        URL.revokeObjectURL(docPreview.objectUrl);
      }
    };
  }, [docPreview]);

  const openDocPreview = async (doc: ProviderDocument) => {
    setDocPreview({ doc, objectUrl: null, loading: true, error: null });
    try {
      const blob = await apiClient.getBlob(`/admin/rentals/documents/${doc.id}/file`);
      const url = URL.createObjectURL(blob);
      setDocPreview({ doc, objectUrl: url, loading: false, error: null });
    } catch (err) {
      setDocPreview({
        doc,
        objectUrl: null,
        loading: false,
        error: extractApiErrorMessage(err, "Failed to load document."),
      });
    }
  };

  const closeDocPreview = () => {
    if (docPreview?.objectUrl) URL.revokeObjectURL(docPreview.objectUrl);
    setDocPreview(null);
  };

  const handleReviewDocument = async (
    doc: ProviderDocument,
    decision: "approved" | "rejected"
  ) => {
    const reason =
      decision === "rejected"
        ? window.prompt("Rejection reason for this document:", "Unreadable or invalid document") ||
          "Rejected by admin"
        : undefined;
    try {
      await apiClient.post(
        `/admin/rentals/documents/${doc.id}/review?decision=${decision}${
          reason ? `&reason=${encodeURIComponent(reason)}` : ""
        }`
      );
      queryClient.invalidateQueries({ queryKey: ["admin", "rentals"] });
      toast.success(`Document marked ${decision}`);
      closeDocPreview();
    } catch (err) {
      toast.error("Document review failed", extractApiErrorMessage(err));
    }
  };

  const handleApproveApp = async (app: ProviderApplicationDetail) => {
    const res = await reviewMut.mutateAsync({
      applicationId: app.id,
      action: "approve",
      notes: "Approved via Admin Console",
    });
    if (res.invitation) {
      setInviteModal({
        businessName: app.business_name,
        activationLink: res.invitation.activation_link,
        expiresAt: res.invitation.expires_at,
        emailDelivered: res.invitation.email_delivered,
        emailDetail: res.invitation.email_detail,
      });
    }
  };

  const handleReissueInvite = async (appId: string, businessName: string) => {
    try {
      const res = await apiClient.post<{
        invitation: {
          activation_link: string;
          expires_at: string;
          email_delivered: boolean;
          email_detail: string;
        };
      }>(`/admin/rentals/applications/${appId}/invite`);
      setInviteModal({
        businessName,
        activationLink: res.invitation.activation_link,
        expiresAt: res.invitation.expires_at,
        emailDelivered: res.invitation.email_delivered,
        emailDetail: res.invitation.email_detail,
      });
      toast.success("Fresh single-use invite issued");
    } catch (err) {
      toast.error("Could not issue invite", extractApiErrorMessage(err));
    }
  };

  const handleModalActionSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!actionModal) return;
    await reviewMut.mutateAsync({
      applicationId: actionModal.app.id,
      action: actionModal.action,
      reason: actionReason.trim(),
      notes: actionReason.trim(),
    });
    setActionModal(null);
    setActionReason("");
  };

  const handleToggleSuspend = async (p: ProviderProfile) => {
    const isSusp = p.status === "suspended";
    const reason = isSusp
      ? "Reactivated by Super Admin"
      : window.prompt("Reason for suspending this partner:", "Policy compliance review");
    if (!isSusp && !reason) return;
    try {
      await apiClient.post(`/admin/rentals/providers/${p.id}/suspend`, {
        action: isSusp ? "reactivate" : "suspend",
        reason,
      });
      queryClient.invalidateQueries({ queryKey: ["admin", "rentals"] });
      toast.success(isSusp ? "Partner reactivated" : "Partner suspended");
    } catch (err) {
      toast.error("Action failed", extractApiErrorMessage(err));
    }
  };

  const handleReverify = async (p: ProviderProfile) => {
    try {
      await apiClient.post(`/admin/rentals/providers/${p.id}/reverify`);
      queryClient.invalidateQueries({ queryKey: ["admin", "rentals"] });
      toast.success("Partner re-verification cleared");
    } catch (err) {
      toast.error("Re-verify failed", extractApiErrorMessage(err));
    }
  };

  const handleSetCommission = async (p: ProviderProfile) => {
    const val = window.prompt(
      `Override platform commission % for ${p.business_name} (leave empty to reset to global default):`,
      p.commission_rate_override_percent !== null && p.commission_rate_override_percent !== undefined
        ? String(p.commission_rate_override_percent)
        : ""
    );
    if (val === null) return;
    const trimmed = val.trim();
    const qParam = trimmed ? `?commission_rate_percent=${encodeURIComponent(trimmed)}` : "";
    try {
      await apiClient.patch(`/admin/rentals/providers/${p.id}/commission${qParam}`);
      queryClient.invalidateQueries({ queryKey: ["admin", "rentals"] });
      toast.success("Partner commission rate updated");
    } catch (err) {
      toast.error("Commission update failed", extractApiErrorMessage(err));
    }
  };

  return (
    <div className="space-y-8">
      {/* Partner Onboarding Queue */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-bold text-text-primary">
            Partner Applications & Verification Queue
          </h2>
          <div className="flex flex-wrap gap-2">
            <Input
              placeholder="Search code, agency, owner, email..."
              leftIcon={<Search className="h-4 w-4" />}
              value={searchQ}
              onChange={(e) => setSearchQ(e.target.value)}
              containerClassName="w-64"
            />
            <select
              value={appStatus}
              onChange={(e) => setAppStatus(e.target.value)}
              className="h-10 rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
            >
              <option value="">All Statuses</option>
              <option value="pending">Pending</option>
              <option value="under_review">Under Review</option>
              <option value="additional_info_required">Info Requested</option>
              <option value="approved">Approved</option>
              <option value="rejected">Rejected</option>
            </select>
          </div>
        </div>

        {applications.length === 0 ? (
          <Card>
            <CardContent className="py-10 text-center text-sm text-text-muted">
              No partner applications match your current filter.
            </CardContent>
          </Card>
        ) : (
          <div className="space-y-4">
            {applications.map((app) => (
              <Card key={app.id}>
                <CardContent className="p-5 space-y-4">
                  <div className="flex flex-wrap items-start justify-between gap-3 border-b border-surface-border pb-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-bold rounded bg-surface-tertiary px-2 py-0.5">
                          {app.application_code}
                        </span>
                        <Badge
                          variant={
                            app.status === "approved"
                              ? "success"
                              : app.status === "rejected" || app.status === "suspended"
                              ? "error"
                              : "warning"
                          }
                        >
                          {app.status.replace(/_/g, " ")}
                        </Badge>
                        {app.provider_status && (
                          <Badge variant="info">Account: {app.provider_status}</Badge>
                        )}
                      </div>
                      <h3 className="mt-1 text-base font-bold text-text-primary">
                        {app.business_name} ({app.business_type.replace(/_/g, " ")})
                      </h3>
                      <p className="text-xs text-text-secondary">
                        Owner: <strong>{app.owner_name}</strong> · {app.email} · {app.mobile_number}{" "}
                        · {app.primary_city_name}
                      </p>
                    </div>

                    <div className="flex flex-wrap gap-2">
                      {app.status !== "approved" && (
                        <>
                          {app.status === "pending" && (
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() =>
                                setActionModal({ app, action: "under_review" })
                              }
                            >
                              Mark Under Review
                            </Button>
                          )}
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() =>
                              setActionModal({ app, action: "request_info" })
                            }
                          >
                            Request Info
                          </Button>
                          <Button
                            size="sm"
                            leftIcon={<CheckCircle2 className="h-3.5 w-3.5" />}
                            isLoading={reviewMut.isPending}
                            onClick={() => handleApproveApp(app)}
                          >
                            Approve & Issue Invite
                          </Button>
                          <Button
                            variant="destructive"
                            size="sm"
                            leftIcon={<XCircle className="h-3.5 w-3.5" />}
                            onClick={() => setActionModal({ app, action: "reject" })}
                          >
                            Reject
                          </Button>
                        </>
                      )}

                      {app.status === "approved" && app.provider_status === "pending_activation" && (
                        <Button
                          variant="outline"
                          size="sm"
                          leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
                          onClick={() => handleReissueInvite(app.id, app.business_name)}
                        >
                          Re-issue Activation Link
                        </Button>
                      )}
                    </div>
                  </div>

                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2 text-xs text-text-secondary">
                    <div className="space-y-1">
                      <p>
                        <strong>Address:</strong> {app.business_address}
                      </p>
                      <p>
                        <strong>Service Areas:</strong>{" "}
                        {app.service_areas.length > 0 ? app.service_areas.join(", ") : "—"}
                      </p>
                      <p>
                        <strong>PAN:</strong> {app.pan_number || "—"} · <strong>GST:</strong>{" "}
                        {app.gst_number || "—"} · <strong>Est. Fleet:</strong>{" "}
                        {app.fleet_size_estimate ?? "—"}
                      </p>
                      {app.operational_notes && (
                        <p>
                          <strong>Notes:</strong> {app.operational_notes}
                        </p>
                      )}
                    </div>

                    <div className="space-y-2">
                      <p className="font-semibold text-text-primary">
                        Private KYC Verification Documents ({app.documents.length})
                      </p>
                      {app.documents.length === 0 ? (
                        <p className="text-amber-700">No documents uploaded yet.</p>
                      ) : (
                        <div className="flex flex-wrap gap-2">
                          {app.documents.map((doc) => (
                            <button
                              key={doc.id}
                              type="button"
                              onClick={() => openDocPreview(doc)}
                              className="inline-flex items-center gap-1.5 rounded-lg border border-surface-border bg-surface-secondary px-2.5 py-1.5 text-xs font-medium text-text-primary hover:border-brand-400"
                            >
                              <Eye className="h-3.5 w-3.5 text-brand-500" />
                              <span className="capitalize">
                                {doc.document_type.replace(/_/g, " ")}
                              </span>
                              <Badge
                                variant={
                                  doc.status === "approved" || doc.status === "verified"
                                    ? "success"
                                    : doc.status === "rejected"
                                    ? "error"
                                    : "default"
                                }
                              >
                                {doc.status}
                              </Badge>
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </section>

      {/* Provisioned Car Providers */}
      <section className="space-y-4 border-t border-surface-border pt-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-bold text-text-primary flex items-center gap-2">
            <Building2 className="h-5 w-5 text-brand-500" />
            Onboarded Car Rental Partners ({providers.length})
          </h2>
          <select
            value={provStatus}
            onChange={(e) => setProvStatus(e.target.value)}
            className="h-10 rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
          >
            <option value="">All Accounts</option>
            <option value="approved">Active / Approved</option>
            <option value="pending_activation">Pending Activation</option>
            <option value="suspended">Suspended</option>
          </select>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {providers.map((p) => (
            <Card key={p.id}>
              <CardHeader className="pb-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle className="text-base">{p.business_name}</CardTitle>
                  <div className="flex gap-1.5">
                    {p.requires_reverification && (
                      <Badge variant="warning">
                        <ShieldAlert className="h-3 w-3" /> Needs Re-verify
                      </Badge>
                    )}
                    <Badge
                      variant={
                        p.status === "approved"
                          ? "success"
                          : p.status === "suspended"
                          ? "error"
                          : "warning"
                      }
                    >
                      {p.status}
                    </Badge>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="space-y-3 text-xs text-text-secondary">
                <p>
                  Owner: <strong>{p.owner_name}</strong> · {p.contact_email} · {p.contact_phone}
                </p>
                <p>
                  City: {p.primary_city_name} · Commission Override:{" "}
                  <strong>
                    {p.commission_rate_override_percent !== null &&
                    p.commission_rate_override_percent !== undefined
                      ? `${p.commission_rate_override_percent}%`
                      : "Global default"}
                  </strong>
                </p>
                <div className="flex flex-wrap gap-2 pt-1">
                  {p.requires_reverification && (
                    <Button
                      size="sm"
                      leftIcon={<ShieldCheck className="h-3.5 w-3.5" />}
                      onClick={() => handleReverify(p)}
                    >
                      Clear Re-verification
                    </Button>
                  )}
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => handleSetCommission(p)}
                  >
                    Commission %
                  </Button>
                  <Button
                    variant={p.status === "suspended" ? "outline" : "destructive"}
                    size="sm"
                    onClick={() => handleToggleSuspend(p)}
                  >
                    {p.status === "suspended" ? "Reactivate Partner" : "Suspend Partner"}
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      </section>

      {/* Action Reason Modal */}
      <Modal
        open={Boolean(actionModal)}
        onOpenChange={(o) => !o && setActionModal(null)}
        title={
          actionModal?.action === "reject"
            ? "Reject Partner Application"
            : actionModal?.action === "request_info"
            ? "Request Additional Information / Documents"
            : "Mark Application Under Review"
        }
      >
        <form onSubmit={handleModalActionSubmit} className="space-y-4">
          <textarea
            required={actionModal?.action !== "under_review"}
            rows={3}
            value={actionReason}
            onChange={(e) => setActionReason(e.target.value)}
            placeholder="Enter clear guidance or reason..."
            className="w-full rounded-lg border border-surface-border px-3 py-2 text-sm focus-ring"
          />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setActionModal(null)}>
              Cancel
            </Button>
            <Button type="submit" isLoading={reviewMut.isPending}>
              Confirm
            </Button>
          </div>
        </form>
      </Modal>

      {/* Activation Invite Modal */}
      <Modal
        open={Boolean(inviteModal)}
        onOpenChange={(o) => !o && setInviteModal(null)}
        title="Single-Use Partner Activation Invite"
        description={
          inviteModal
            ? `Generated for ${inviteModal.businessName}. Expires at ${inviteModal.expiresAt}.`
            : undefined
        }
      >
        {inviteModal && (
          <div className="space-y-4 text-xs">
            <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-emerald-900 space-y-1">
              <p className="font-bold flex items-center gap-1.5">
                <KeyRound className="h-4 w-4 text-emerald-600" />
                Zero Plaintext Passwords Used
              </p>
              <p>
                This link is cryptographically single-use and lets the partner verify their contact
                and create their own password cleanly.
              </p>
              <p>Email Status: {inviteModal.emailDetail}</p>
            </div>

            <div className="rounded-lg border border-surface-border bg-surface-secondary p-3 font-mono break-all text-[11px]">
              {inviteModal.activationLink}
            </div>

            <div className="flex justify-end gap-2">
              <Button
                type="button"
                leftIcon={<Copy className="h-3.5 w-3.5" />}
                onClick={() => {
                  navigator.clipboard.writeText(inviteModal.activationLink);
                  toast.success("Activation link copied");
                }}
              >
                Copy Activation Link
              </Button>
            </div>
          </div>
        )}
      </Modal>

      {/* Authenticated KYC Doc Viewer Modal */}
      <Modal
        open={Boolean(docPreview)}
        onOpenChange={(o) => !o && closeDocPreview()}
        title={
          docPreview
            ? `${docPreview.doc.document_type.replace(/_/g, " ").toUpperCase()} — ${
                docPreview.doc.file_name
              }`
            : undefined
        }
      >
        {docPreview && (
          <div className="space-y-4">
            {docPreview.loading ? (
              <p className="py-8 text-center text-sm text-text-secondary">
                Loading private verification document...
              </p>
            ) : docPreview.error ? (
              <p className="rounded-lg bg-red-50 p-3 text-xs text-red-800">{docPreview.error}</p>
            ) : docPreview.objectUrl ? (
              docPreview.doc.mime_type === "application/pdf" ? (
                <iframe
                  src={docPreview.objectUrl}
                  title={docPreview.doc.file_name}
                  className="h-[420px] w-full rounded-xl border border-surface-border"
                />
              ) : (
                /* eslint-disable-next-line @next/next/no-img-element */
                <img
                  src={docPreview.objectUrl}
                  alt={docPreview.doc.file_name}
                  className="max-h-[420px] w-full rounded-xl object-contain bg-slate-900"
                />
              )
            ) : null}

            <div className="flex flex-wrap justify-between gap-2 border-t border-surface-border pt-3">
              {docPreview.objectUrl && (
                <a
                  href={docPreview.objectUrl}
                  download={docPreview.doc.file_name}
                  className="inline-flex h-9 items-center rounded-lg border border-surface-border px-3 text-xs font-semibold text-text-primary hover:bg-surface-secondary"
                >
                  Download Copy
                </a>
              )}
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="destructive"
                  onClick={() => handleReviewDocument(docPreview.doc, "rejected")}
                >
                  Reject Document
                </Button>
                <Button
                  size="sm"
                  onClick={() => handleReviewDocument(docPreview.doc, "approved")}
                >
                  Approve Document
                </Button>
              </div>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
