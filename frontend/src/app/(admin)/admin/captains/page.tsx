"use client";

import * as React from "react";
import {
  AlertTriangle,
  Bike,
  Check,
  CheckCircle2,
  Download,
  ExternalLink,
  Eye,
  FileText,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  ShieldOff,
  X,
} from "lucide-react";
import { Badge, type BadgeProps } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { Modal } from "@/components/ui/Modal";
import {
  extractApiErrorMessage,
  useAdminCaptains,
  useAdminCities,
  useApproveCaptain,
  useRejectCaptain,
  useReviewCaptainDocument,
  useReviewCaptainVehicle,
  useSuspendCaptain,
} from "@/hooks/useAdmin";
import { VehicleIllustration } from "@/components/shared/VehicleIllustration";
import { toast } from "@/components/ui/Toast";
import { apiClient } from "@/lib/api-client";
import { formatINR } from "@/lib/utils";
import { useAdminScopeStore } from "@/store/adminScopeStore";
import { Captain, CaptainDocument, CaptainStatus } from "@/types";

function getDocumentByType(cap: Captain | null | undefined, docType: string) {
  return cap?.documents?.find((d) => d.document_type === docType) ?? null;
}

/** Format internal no-licence sanction codes for admin review modals. */
function formatNoLicenseStatus(sanction?: string | null): string {
  if (!sanction) return "Not provided";
  if (sanction === "SELF_DECLARED_SOLE_RESPONSIBILITY") {
    return "Self-Declared Sole Responsibility";
  }
  return sanction;
}

function formatFileSize(bytes?: number | null): string | null {
  if (!bytes || bytes <= 0) return null;
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

const statusVariant: Record<CaptainStatus, BadgeProps["variant"]> = {
  pending_verification: "warning",
  approved: "success",
  rejected: "error",
  suspended: "default",
};

export default function AdminCaptainsPage() {
  const selectedScopeCityId = useAdminScopeStore((s) => s.selectedCityId);
  const [statusFilter, setStatusFilter] = React.useState("all");
  const [cityFilter, setCityFilter] = React.useState("all");
  const [search, setSearch] = React.useState("");
  const [page, setPage] = React.useState(0);
  const pageSize = 20;

  const effectiveCityId =
    cityFilter !== "all"
      ? cityFilter
      : selectedScopeCityId
      ? selectedScopeCityId
      : undefined;

  const citiesQuery = useAdminCities();
  const captainsQuery = useAdminCaptains({
    ...(statusFilter !== "all" ? { status: statusFilter } : {}),
    ...(effectiveCityId ? { city_id: effectiveCityId } : {}),
    skip: page * pageSize,
    limit: pageSize,
  });

  const approveCaptain = useApproveCaptain();
  const rejectCaptain = useRejectCaptain();
  const suspendCaptain = useSuspendCaptain();
  const reviewDoc = useReviewCaptainDocument();
  const reviewVehicle = useReviewCaptainVehicle();

  const [approveTarget, setApproveTarget] = React.useState<Captain | null>(
    null
  );
  const [rejectTarget, setRejectTarget] = React.useState<Captain | null>(null);
  const [rejectReason, setRejectReason] = React.useState("");
  const [viewTargetId, setViewTargetId] = React.useState<string | null>(null);
  const [docRejectId, setDocRejectId] = React.useState<string | null>(null);
  const [docRejectReason, setDocRejectReason] = React.useState("");
  const [previewFile, setPreviewFile] = React.useState<{
    title: string;
    fileName: string;
    url: string;
    mimeType: string;
  } | null>(null);
  const [previewLoadingId, setPreviewLoadingId] = React.useState<string | null>(
    null
  );

  const closePreview = React.useCallback(() => {
    setPreviewFile((prev) => {
      if (prev?.url) URL.revokeObjectURL(prev.url);
      return null;
    });
  }, []);

  React.useEffect(() => {
    return () => {
      if (previewFile?.url) {
        URL.revokeObjectURL(previewFile.url);
      }
    };
  }, [previewFile]);

  const handleViewDocument = async (
    captainId: string,
    doc: CaptainDocument
  ) => {
    setPreviewLoadingId(doc.id);
    try {
      const blob = await apiClient.getBlob(
        `/admin/captains/${captainId}/documents/${doc.id}/file`
      );
      const resolvedMime =
        doc.mime_type || blob.type || "application/octet-stream";
      const typedBlob =
        blob.type === resolvedMime
          ? blob
          : new Blob([blob], { type: resolvedMime });
      const url = URL.createObjectURL(typedBlob);
      setPreviewFile((prev) => {
        if (prev?.url) URL.revokeObjectURL(prev.url);
        return {
          title: doc.document_type.replace(/_/g, " "),
          fileName: doc.file_name || "document",
          url,
          mimeType: resolvedMime,
        };
      });
    } catch (err) {
      toast.error(
        extractApiErrorMessage(
          err,
          "Unable to load document preview. Ask the captain to re-upload this file."
        )
      );
    } finally {
      setPreviewLoadingId(null);
    }
  };

  const captains = React.useMemo(
    () => captainsQuery.data ?? [],
    [captainsQuery.data]
  );

  const filtered = React.useMemo(() => {
    if (!search.trim()) return captains;
    const q = search.toLowerCase();
    return captains.filter(
      (cap) =>
        cap.full_name?.toLowerCase().includes(q) ||
        cap.mobile_number?.toLowerCase().includes(q) ||
        cap.email?.toLowerCase().includes(q)
    );
  }, [captains, search]);

  const viewTarget = React.useMemo(
    () => captains.find((c) => c.id === viewTargetId) ?? null,
    [captains, viewTargetId]
  );

  const handleConfirmApprove = async () => {
    if (!approveTarget) return;
    await approveCaptain.mutateAsync(approveTarget.id);
    setApproveTarget(null);
  };

  const handleConfirmReject = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rejectTarget || !rejectReason.trim()) return;
    await rejectCaptain.mutateAsync({
      captainId: rejectTarget.id,
      reason: rejectReason.trim(),
    });
    setRejectTarget(null);
    setRejectReason("");
  };

  const cities = citiesQuery.data ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">
            Captains Management
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Review captain onboarding applications, KYC documents, and active
            fleet.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            variant={
              statusFilter === "pending_verification" ? "primary" : "outline"
            }
            onClick={() => {
              setStatusFilter(
                statusFilter === "pending_verification"
                  ? "all"
                  : "pending_verification"
              );
              setPage(0);
            }}
          >
            Pending Review
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={() => captainsQuery.refetch()}
            leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
          >
            Refresh
          </Button>
        </div>
      </div>

      {/* Filter Bar */}
      <Card>
        <CardContent className="grid gap-3 p-4 md:grid-cols-4">
          <div className="md:col-span-2">
            <Input
              placeholder="Search by name, email, or mobile number..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              leftIcon={<Search className="h-4 w-4" />}
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(0);
            }}
            aria-label="Filter by status"
            className="h-10 rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
          >
            <option value="all">All Statuses</option>
            <option value="pending_verification">Pending Verification</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
            <option value="suspended">Suspended</option>
          </select>
          <select
            value={cityFilter}
            onChange={(e) => {
              setCityFilter(e.target.value);
              setPage(0);
            }}
            aria-label="Filter by city"
            className="h-10 rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
          >
            <option value="all">
              {selectedScopeCityId ? "Current Header Scope" : "All Cities"}
            </option>
            {cities.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </CardContent>
      </Card>

      {/* Captains Table */}
      {captainsQuery.isLoading ? (
        <Card>
          <CardContent className="py-12">
            <LoadingSpinner label="Loading captains from backend..." />
          </CardContent>
        </Card>
      ) : captainsQuery.isError ? (
        <Card className="border-red-200 bg-red-50/40">
          <CardContent className="flex flex-col items-center gap-3 py-12 text-center">
            <AlertTriangle className="h-8 w-8 text-status-error" />
            <p className="text-base font-semibold text-text-primary">
              Failed to load captains
            </p>
            <p className="max-w-md text-sm text-text-secondary">
              {extractApiErrorMessage(captainsQuery.error)}
            </p>
            <Button
              size="sm"
              variant="outline"
              onClick={() => captainsQuery.refetch()}
              leftIcon={<RefreshCw className="h-4 w-4" />}
            >
              Retry
            </Button>
          </CardContent>
        </Card>
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={<Bike className="h-6 w-6" />}
          title="No captains found"
          description="No captains match your current city or status filters."
        />
      ) : (
        <Card>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-surface-border bg-surface-secondary text-xs uppercase text-text-secondary">
                  <tr>
                    <th className="px-5 py-3.5 font-semibold">Captain</th>
                    <th className="px-5 py-3.5 font-semibold">Mobile</th>
                    <th className="px-5 py-3.5 font-semibold">City</th>
                    <th className="px-5 py-3.5 font-semibold">Status</th>
                    <th className="px-5 py-3.5 font-semibold">Documents</th>
                    <th className="px-5 py-3.5 font-semibold">Rating</th>
                    <th className="px-5 py-3.5 font-semibold">Joined</th>
                    <th className="px-5 py-3.5 text-right font-semibold">
                      Actions
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-surface-border">
                  {filtered.map((cap) => (
                    <tr key={cap.id} className="hover:bg-surface-secondary/60">
                      <td className="px-5 py-4">
                        <p className="font-semibold text-text-primary">
                          {cap.full_name || "Unnamed Captain"}
                        </p>
                        {cap.email && (
                          <p className="text-xs text-text-secondary truncate max-w-[190px]">
                            {cap.email}
                          </p>
                        )}
                        {cap.vehicles?.[0]?.registration_number && (
                          <div className="mt-0.5 flex flex-wrap items-center gap-1.5">
                            <span className="font-mono text-xs text-text-muted">
                              {cap.vehicles[0].registration_number}
                            </span>
                            <Badge variant="brand">
                              {cap.vehicles[0].vehicle_category_name || "Bike"}
                            </Badge>
                          </div>
                        )}
                      </td>
                      <td className="px-5 py-4 text-text-secondary">
                        {cap.mobile_number || "—"}
                      </td>
                      <td className="px-5 py-4 text-text-secondary">
                        {cap.city_name || "Unassigned"}
                      </td>
                      <td className="px-5 py-4">
                        <Badge variant={statusVariant[cap.status]}>
                          {cap.status.replace("_", " ")}
                        </Badge>
                      </td>
                      <td className="px-5 py-4">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge
                            variant={
                              cap.documents_status === "approved"
                                ? "success"
                                : cap.documents_status === "rejected"
                                ? "error"
                                : "info"
                            }
                          >
                            {cap.documents_status?.replace("_", " ") ??
                              `${cap.documents?.length ?? 0} docs`}
                          </Badge>
                          <Badge
                            variant={cap.kyc_complete ? "success" : "warning"}
                          >
                            {cap.kyc_complete ? "KYC Ready" : "KYC Pending"}
                          </Badge>
                          {cap.has_driving_license === false && (
                            <Badge
                              variant={
                                cap.kyc_declaration_accepted
                                  ? "warning"
                                  : "error"
                              }
                            >
                              No DL •{" "}
                              {cap.kyc_declaration_accepted
                                ? "Declared"
                                : "No Decl"}
                            </Badge>
                          )}
                        </div>
                      </td>
                      <td className="px-5 py-4 font-medium">
                        {cap.rating_average.toFixed(1)} ★
                      </td>
                      <td className="px-5 py-4 text-xs text-text-secondary">
                        {cap.created_at
                          ? new Date(cap.created_at).toLocaleDateString("en-IN")
                          : "—"}
                      </td>
                      <td className="px-5 py-4">
                        <div className="flex items-center justify-end gap-1.5">
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => setViewTargetId(cap.id)}
                            title="View captain & documents"
                          >
                            <Eye className="h-4 w-4" />
                          </Button>
                          {cap.status !== "approved" && (
                            <Button
                              size="sm"
                              variant="primary"
                              onClick={() => setApproveTarget(cap)}
                              leftIcon={<Check className="h-3.5 w-3.5" />}
                            >
                              Approve
                            </Button>
                          )}
                          {cap.status !== "rejected" && (
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => setRejectTarget(cap)}
                              title="Reject"
                            >
                              <X className="h-3.5 w-3.5 text-status-error" />
                            </Button>
                          )}
                          {cap.status !== "suspended" && (
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() => suspendCaptain.mutate(cap.id)}
                              title="Suspend"
                            >
                              <ShieldOff className="h-3.5 w-3.5 text-text-muted" />
                            </Button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Pagination */}
            <div className="flex items-center justify-between border-t border-surface-border px-5 py-3.5 text-xs text-text-secondary">
              <span>Showing {filtered.length} captains</span>
              <div className="flex items-center gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page === 0}
                  onClick={() => setPage((p) => Math.max(0, p - 1))}
                >
                  Previous
                </Button>
                <span className="px-2 font-medium">Page {page + 1}</span>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={captains.length < pageSize}
                  onClick={() => setPage((p) => p + 1)}
                >
                  Next
                </Button>
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Approve Confirmation Modal */}
      <Modal
        open={!!approveTarget}
        onOpenChange={(open) => !open && setApproveTarget(null)}
        title="Approve Captain"
        description={`Confirm onboarding approval for ${
          approveTarget?.full_name || approveTarget?.mobile_number
        }?`}
      >
        <div className="space-y-4">
          {approveTarget && (
            <div className="rounded-xl border border-surface-border bg-surface-secondary/60 p-3.5 text-xs space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-text-primary uppercase tracking-wider">
                  KYC Verification Summary
                </span>
                <Badge variant={approveTarget.kyc_complete ? "success" : "warning"}>
                  {approveTarget.kyc_complete ? "Checklist Complete" : "Incomplete KYC"}
                </Badge>
              </div>
              <div className="grid grid-cols-2 gap-2 pt-1">
                <div className="rounded-lg bg-surface-primary px-2.5 py-2 border border-surface-border">
                  <p className="text-text-muted">Aadhaar Front</p>
                  <p className="font-semibold text-text-primary mt-0.5">
                    {getDocumentByType(approveTarget, "aadhaar_front")
                      ? "Uploaded"
                      : "Missing"}
                  </p>
                </div>
                <div className="rounded-lg bg-surface-primary px-2.5 py-2 border border-surface-border">
                  <p className="text-text-muted">Aadhaar Back</p>
                  <p className="font-semibold text-text-primary mt-0.5">
                    {getDocumentByType(approveTarget, "aadhaar_back")
                      ? "Uploaded"
                      : "Missing"}
                  </p>
                </div>
                <div className="rounded-lg bg-surface-primary px-2.5 py-2 border border-surface-border">
                  <p className="text-text-muted">Driving Licence</p>
                  <p className="font-semibold text-text-primary mt-0.5">
                    {approveTarget.has_driving_license === false
                      ? "Declared No Licence"
                      : getDocumentByType(approveTarget, "driving_license_front")
                      ? "Uploaded"
                      : "Missing"}
                  </p>
                </div>
                <div className="rounded-lg bg-surface-primary px-2.5 py-2 border border-surface-border">
                  <p className="text-text-muted">Legal Declaration</p>
                  <p className="font-semibold text-text-primary mt-0.5">
                    {approveTarget.kyc_declaration_accepted
                      ? "Accepted"
                      : "Not Accepted"}
                  </p>
                </div>
              </div>
              {approveTarget.has_driving_license === false &&
                approveTarget.no_license_sanction && (
                  <p className="text-text-secondary pt-1">
                    <span className="font-semibold text-text-primary">
                      No-Licence Declaration:
                    </span>{" "}
                    {formatNoLicenseStatus(approveTarget.no_license_sanction)}
                  </p>
                )}
            </div>
          )}

          {!approveTarget?.kyc_complete && (
            <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-amber-600" />
              <p>
                This captain has not completed all Aadhaar, Licence/No-Licence
                and Legal Declaration steps yet. You may still confirm approval
                if verified offline.
              </p>
            </div>
          )}

          <p className="text-sm text-text-secondary">
            Once approved, any submitted KYC documents will also be marked
            approved automatically and the captain will be able to toggle online
            immediately in{" "}
            <strong className="text-text-primary">
              {approveTarget?.city_name || "their assigned city"}
            </strong>
            .
          </p>
          <div className="flex justify-end gap-3">
            <Button variant="outline" onClick={() => setApproveTarget(null)}>
              Cancel
            </Button>
            <Button
              onClick={handleConfirmApprove}
              isLoading={approveCaptain.isPending}
            >
              Confirm Approval
            </Button>
          </div>
        </div>
      </Modal>

      {/* Reject Reason Modal */}
      <Modal
        open={!!rejectTarget}
        onOpenChange={(open) => !open && setRejectTarget(null)}
        title="Reject Captain Application"
        description={rejectTarget?.full_name || rejectTarget?.mobile_number || undefined}
      >
        <form onSubmit={handleConfirmReject} className="space-y-4">
          <Input
            label="Rejection Reason"
            placeholder="Blurry driving licence / Invalid RC"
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
              isLoading={rejectCaptain.isPending}
            >
              Reject Captain
            </Button>
          </div>
        </form>
      </Modal>

      {/* View Captain & Review Documents Modal */}
      <Modal
        open={!!viewTarget}
        onOpenChange={(open) => {
          if (!open) {
            setViewTargetId(null);
            setDocRejectId(null);
            setDocRejectReason("");
          }
        }}
        title={viewTarget?.full_name || "Captain Details"}
        description={viewTarget?.mobile_number || undefined}
        className="max-w-2xl"
      >
        {viewTarget && (
          <div className="space-y-5 text-sm max-h-[75vh] overflow-y-auto pr-1">
            <div className="grid gap-3 rounded-xl bg-surface-secondary p-4 sm:grid-cols-2">
              <p>
                <span className="text-text-secondary">Mobile:</span>{" "}
                <span className="font-semibold">
                  {viewTarget.mobile_number || "Not added"}
                </span>
              </p>
              <p>
                <span className="text-text-secondary">Email:</span>{" "}
                <span className="font-semibold break-all">
                  {viewTarget.email || "Not provided"}
                </span>
              </p>
              <p>
                <span className="text-text-secondary">City:</span>{" "}
                <span className="font-semibold">
                  {viewTarget.city_name || "Unassigned"}
                </span>
              </p>
              <p>
                <span className="text-text-secondary">Account Status:</span>{" "}
                <span className="font-semibold capitalize">
                  {viewTarget.status.replace("_", " ")}
                </span>
              </p>
              <p>
                <span className="text-text-secondary">Joined On:</span>{" "}
                <span className="font-semibold">
                  {viewTarget.created_at
                    ? new Date(viewTarget.created_at).toLocaleDateString("en-IN")
                    : "—"}
                </span>
              </p>
              <p>
                <span className="text-text-secondary">Rides &amp; Rating:</span>{" "}
                <span className="font-semibold">
                  {viewTarget.total_rides} rides • {viewTarget.rating_average.toFixed(1)} ★
                </span>
              </p>
              <p>
                <span className="text-text-secondary">Total Earnings:</span>{" "}
                <span className="font-semibold">
                  {formatINR(viewTarget.total_earnings_paise ?? 0)}
                </span>
              </p>
              <p>
                <span className="text-text-secondary">Pending Commission:</span>{" "}
                <span className="font-semibold">
                  {formatINR(viewTarget.outstanding_dues_paise ?? 0)}
                </span>
              </p>
              <div className="sm:col-span-2 border-t border-surface-border/70 pt-3 space-y-2">
                <p className="text-xs font-bold uppercase tracking-wider text-text-secondary">
                  Registered Vehicles &amp; Categories ({viewTarget.vehicles?.length ?? 0})
                </p>
                {(viewTarget.vehicles?.length ?? 0) > 0 ? (
                  <div className="space-y-2">
                    {viewTarget.vehicles!.map((veh) => {
                      const appStatus = veh.approval_status || "approved";
                      return (
                        <div
                          key={veh.id}
                          className="flex flex-wrap items-center justify-between gap-2.5 rounded-xl border border-surface-border bg-surface-primary p-3 text-xs"
                        >
                          <div className="flex items-center gap-2.5 min-w-0">
                            <VehicleIllustration
                              iconKey={veh.vehicle_category_slug || "bike"}
                              className="h-7 w-9"
                            />
                            <div className="min-w-0">
                              <div className="flex flex-wrap items-center gap-1.5">
                                <span className="font-bold text-text-primary">
                                  {veh.year} {veh.make} {veh.model} ({veh.color})
                                </span>
                                <Badge variant="brand">
                                  {veh.vehicle_category_name || "Bike"}
                                </Badge>
                                {veh.is_active && (
                                  <Badge variant="info">Operating</Badge>
                                )}
                                <Badge
                                  variant={
                                    appStatus === "approved"
                                      ? "success"
                                      : appStatus === "rejected"
                                      ? "error"
                                      : "warning"
                                  }
                                >
                                  {appStatus.replace("_", " ")}
                                </Badge>
                              </div>
                              <p className="font-mono text-text-secondary">
                                {veh.registration_number}
                              </p>
                            </div>
                          </div>

                          <div className="flex items-center gap-1.5">
                            {appStatus !== "approved" && (
                              <Button
                                size="sm"
                                variant="primary"
                                isLoading={reviewVehicle.isPending}
                                onClick={() =>
                                  reviewVehicle.mutate({
                                    captainId: viewTarget.id,
                                    vehicleId: veh.id,
                                    status: "approved",
                                  })
                                }
                              >
                                Approve Vehicle
                              </Button>
                            )}
                            {appStatus !== "rejected" && (
                              <Button
                                size="sm"
                                variant="outline"
                                isLoading={reviewVehicle.isPending}
                                onClick={() =>
                                  reviewVehicle.mutate({
                                    captainId: viewTarget.id,
                                    vehicleId: veh.id,
                                    status: "rejected",
                                    rejection_reason:
                                      "Vehicle details/category did not match submitted verification",
                                  })
                                }
                              >
                                Reject
                              </Button>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <p className="font-semibold text-status-error">
                    No vehicle registered yet
                  </p>
                )}
              </div>
            </div>

            {/* Identity, Licence & Legal Declaration Panel */}
            <div className="rounded-xl border border-surface-border bg-surface-secondary/50 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-text-secondary">
                  {viewTarget.kyc_complete ? (
                    <ShieldCheck className="h-4 w-4 text-emerald-600" />
                  ) : (
                    <ShieldAlert className="h-4 w-4 text-amber-600" />
                  )}
                  Identity, Licence &amp; Legal Declaration
                </h4>
                <Badge variant={viewTarget.kyc_complete ? "success" : "warning"}>
                  {viewTarget.kyc_complete ? "KYC Complete" : "KYC Incomplete"}
                </Badge>
              </div>

              <div className="grid gap-2.5 sm:grid-cols-3 text-xs">
                {(
                  [
                    {
                      label: "Aadhaar Front",
                      doc: getDocumentByType(viewTarget, "aadhaar_front"),
                    },
                    {
                      label: "Aadhaar Back",
                      doc: getDocumentByType(viewTarget, "aadhaar_back"),
                    },
                  ] as const
                ).map(({ label, doc }) => (
                  <div
                    key={label}
                    className="rounded-lg border border-surface-border bg-surface-primary p-2.5"
                  >
                    <p className="text-text-muted">{label}</p>
                    <div className="mt-1 flex items-center gap-1.5 font-semibold text-text-primary">
                      {doc ? (
                        <>
                          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                          <span className="capitalize">
                            {doc.status.replace("_", " ")}
                          </span>
                        </>
                      ) : (
                        <span className="text-status-error">Missing</span>
                      )}
                    </div>
                  </div>
                ))}

                <div className="rounded-lg border border-surface-border bg-surface-primary p-2.5">
                  <p className="text-text-muted">Driving Licence</p>
                  <div className="mt-1 flex items-center gap-1.5 font-semibold text-text-primary">
                    {viewTarget.has_driving_license === false ? (
                      <span className="text-amber-700">No Licence Declared</span>
                    ) : getDocumentByType(viewTarget, "driving_license_front") ? (
                      <>
                        <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                        <span className="capitalize">
                          {getDocumentByType(
                            viewTarget,
                            "driving_license_front"
                          )?.status.replace("_", " ")}
                        </span>
                      </>
                    ) : (
                      <span className="text-status-error">Missing</span>
                    )}
                  </div>
                </div>
              </div>

              {viewTarget.has_driving_license === false && (
                <div className="rounded-lg border border-amber-200 bg-amber-50/90 p-3 text-xs space-y-1.5 text-amber-950">
                  <p className="font-semibold text-amber-900">
                    Captain selected &ldquo;Don&apos;t have Driving Licence&rdquo;
                  </p>
                  <p>
                    <span className="font-semibold">Declaration Status:</span>{" "}
                    {formatNoLicenseStatus(viewTarget.no_license_sanction)}
                  </p>
                  <p>
                    <span className="font-semibold">Responsibility Statement:</span>{" "}
                    {viewTarget.no_license_statement || "Not provided"}
                  </p>
                </div>
              )}

              <div className="rounded-lg border border-surface-border bg-surface-primary p-3 text-xs space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-text-primary">
                    Legal Indemnity &amp; Authenticity Declaration
                  </span>
                  <Badge
                    variant={
                      viewTarget.kyc_declaration_accepted ? "success" : "error"
                    }
                  >
                    {viewTarget.kyc_declaration_accepted
                      ? "Accepted"
                      : "Not Accepted"}
                  </Badge>
                </div>
                {viewTarget.kyc_declaration_accepted ? (
                  <>
                    {viewTarget.kyc_declaration_text && (
                      <p className="text-text-secondary leading-relaxed">
                        &ldquo;{viewTarget.kyc_declaration_text}&rdquo;
                      </p>
                    )}
                    <p className="text-[11px] text-text-muted">
                      Accepted on{" "}
                      {viewTarget.kyc_declaration_accepted_at
                        ? new Date(
                            viewTarget.kyc_declaration_accepted_at
                          ).toLocaleString("en-IN")
                        : "recorded time"}
                      {viewTarget.kyc_declaration_ip
                        ? ` • IP: ${viewTarget.kyc_declaration_ip}`
                        : ""}
                    </p>
                  </>
                ) : (
                  <p className="text-text-muted">
                    Captain has not accepted the legal declaration checkbox yet.
                  </p>
                )}
              </div>
            </div>

            <div className="space-y-2.5">
              <h4 className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-text-secondary">
                <FileText className="h-4 w-4 text-brand-500" />
                Submitted KYC &amp; Vehicle Documents (
                {viewTarget.documents?.length ?? 0})
              </h4>

              {(viewTarget.documents ?? []).length === 0 ? (
                <p className="rounded-xl border border-dashed border-surface-border p-4 text-center text-xs text-text-muted">
                  No documents uploaded yet.
                </p>
              ) : (
                <div className="divide-y divide-surface-border rounded-xl border border-surface-border">
                  {(viewTarget.documents ?? []).map((doc) => (
                    <div key={doc.id} className="space-y-2 p-3.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <p className="font-semibold capitalize text-text-primary">
                            {doc.document_type.replace(/_/g, " ")}
                          </p>
                          <p className="text-xs text-text-muted">
                            {doc.file_name || doc.file_url || "Uploaded file"}
                            {formatFileSize(doc.file_size_bytes)
                              ? ` • ${formatFileSize(doc.file_size_bytes)}`
                              : ""}
                            {doc.created_at
                              ? ` • Uploaded ${new Date(
                                  doc.created_at
                                ).toLocaleDateString("en-IN")}`
                              : ""}
                          </p>
                        </div>

                        <div className="flex items-center gap-2">
                          <Badge
                            variant={
                              doc.status === "approved"
                                ? "success"
                                : doc.status === "rejected"
                                ? "error"
                                : "warning"
                            }
                          >
                            {doc.status}
                          </Badge>

                          <Button
                            size="sm"
                            variant="outline"
                            isLoading={previewLoadingId === doc.id}
                            onClick={() =>
                              handleViewDocument(viewTarget.id, doc)
                            }
                          >
                            View File
                          </Button>

                          {doc.status !== "approved" && (
                            <Button
                              size="sm"
                              variant="primary"
                              isLoading={reviewDoc.isPending}
                              onClick={() =>
                                reviewDoc.mutate({
                                  captainId: viewTarget.id,
                                  docId: doc.id,
                                  status: "approved",
                                })
                              }
                            >
                              Approve
                            </Button>
                          )}
                          {doc.status !== "rejected" && (
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => setDocRejectId(doc.id)}
                            >
                              Reject
                            </Button>
                          )}
                        </div>
                      </div>

                      {doc.rejection_reason && (
                        <p className="text-xs text-status-error">
                          Reason: {doc.rejection_reason}
                        </p>
                      )}

                      {docRejectId === doc.id && (
                        <div className="flex gap-2 pt-1">
                          <Input
                            placeholder="Reason for rejecting this document..."
                            value={docRejectReason}
                            onChange={(e) => setDocRejectReason(e.target.value)}
                          />
                          <Button
                            size="sm"
                            variant="destructive"
                            isLoading={reviewDoc.isPending}
                            onClick={async () => {
                              await reviewDoc.mutateAsync({
                                captainId: viewTarget.id,
                                docId: doc.id,
                                status: "rejected",
                                rejection_reason:
                                  docRejectReason.trim() ||
                                  "Document unreadable",
                              });
                              setDocRejectId(null);
                              setDocRejectReason("");
                            }}
                          >
                            Confirm
                          </Button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </Modal>

      {/* Document Preview Modal */}
      <Modal
        open={!!previewFile}
        onOpenChange={(open) => !open && closePreview()}
        title={previewFile ? `${previewFile.title}` : "Document Preview"}
        description={previewFile?.fileName}
        className="max-w-3xl"
      >
        {previewFile && (
          <div className="space-y-4">
            <div className="overflow-hidden rounded-xl border border-surface-border bg-surface-secondary/50 flex items-center justify-center min-h-[320px] max-h-[70vh]">
              {previewFile.mimeType.startsWith("image/") ? (
                /* eslint-disable-next-line @next/next/no-img-element */
                <img
                  src={previewFile.url}
                  alt={previewFile.title}
                  className="max-h-[68vh] w-auto object-contain"
                />
              ) : previewFile.mimeType === "application/pdf" ? (
                <iframe
                  src={previewFile.url}
                  title={previewFile.title}
                  className="h-[68vh] w-full"
                />
              ) : (
                <div className="p-6 text-center text-sm text-text-secondary">
                  Inline preview is unavailable for this file type ({previewFile.mimeType}). Use Download below to inspect it.
                </div>
              )}
            </div>

            <div className="flex flex-wrap items-center justify-end gap-2">
              <Button
                variant="outline"
                size="sm"
                leftIcon={<ExternalLink className="h-3.5 w-3.5" />}
                onClick={() =>
                  window.open(previewFile.url, "_blank", "noopener,noreferrer")
                }
              >
                Open in New Tab
              </Button>
              <a
                href={previewFile.url}
                download={previewFile.fileName}
                className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-brand-600 px-3.5 text-xs font-semibold text-white hover:bg-brand-700 transition-colors"
              >
                <Download className="h-3.5 w-3.5" />
                Download File
              </a>
              <Button size="sm" variant="ghost" onClick={closePreview}>
                Close
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
