"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Eye,
  FileText,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Upload,
} from "lucide-react";
import { Badge, type BadgeProps } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { Modal } from "@/components/ui/Modal";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import {
  useCaptainDocuments,
  useCaptainProfile,
  useSaveCaptainKycDeclaration,
  useUploadCaptainDocument,
} from "@/hooks/useCaptain";
import { apiClient } from "@/lib/api-client";
import { toast } from "@/components/ui/Toast";
import { CaptainDocument } from "@/types";

const AADHAAR_SLOTS = [
  {
    type: "aadhaar_front",
    label: "Aadhaar Card (Front)",
    description: "Clear photo or PDF showing your Aadhaar photo, name, and number.",
  },
  {
    type: "aadhaar_back",
    label: "Aadhaar Card (Back)",
    description: "Clear photo or PDF showing your full permanent address & QR.",
  },
] as const;

const DRIVING_LICENSE_SLOTS = [
  {
    type: "driving_license_front",
    label: "Driving Licence (Front)",
    description: "Front side showing DL number, photo, and validity.",
  },
  {
    type: "driving_license_back",
    label: "Driving Licence (Back — Optional)",
    description: "Back side showing two-wheeler class & issue details.",
  },
] as const;

const OPTIONAL_DOC_SLOTS = [
  {
    type: "profile_photo",
    label: "Captain Profile Photo",
    description: "Clear front-facing selfie for passenger identification",
  },
  {
    type: "pan_card",
    label: "PAN Card",
    description: "TDS compliance and payouts",
  },
  {
    type: "vehicle_rc",
    label: "Vehicle Registration (RC)",
    description: "Bike RC matching your registered registration number",
  },
  {
    type: "vehicle_insurance",
    label: "Motor Insurance Policy",
    description: "Active third-party or comprehensive bike insurance",
  },
  {
    type: "vehicle_permit",
    label: "Commercial / Bike Taxi Permit",
    description: "State permit if applicable in your operating city",
  },
  {
    type: "vehicle_fitness",
    label: "PUC / Vehicle Fitness Certificate",
    description: "Valid emission and fitness certificate",
  },
] as const;

const statusConfig: Record<
  string,
  { label: string; variant: BadgeProps["variant"] }
> = {
  not_submitted: { label: "Not Submitted", variant: "default" },
  pending: { label: "Under Review", variant: "warning" },
  submitted: { label: "Submitted", variant: "info" },
  under_review: { label: "Under Review", variant: "warning" },
  approved: { label: "Approved", variant: "success" },
  rejected: { label: "Rejected", variant: "error" },
};

const DEFAULT_NO_LICENSE_STATEMENT =
  "I confirm that I am proceeding without providing a Driving Licence. I understand that operating a vehicle without a valid Driving Licence carries full legal and regulatory obligations under applicable motor vehicle laws, and I accept sole personal legal, civil, financial, and regulatory responsibility for any incident, violation, penalty, injury, or third-party claim arising from my operations, holding Reisen Mobility completely free of liability.";

const DECLARATION_STATEMENT =
  "I hereby declare and affirm that the Aadhaar Card (Front and Back) uploaded by me is genuine, accurate, and legally belongs to me. I acknowledge that under the Motor Vehicles Act, 1988, operating any regulated motor vehicle requires valid authorization/licensing. Having explicitly declared whether I hold a Driving Licence or accepted the no-licence sole-responsibility declaration, I assume full and sole personal legal, regulatory, traffic challan, civil, and criminal responsibility for any accident, injury, third-party claim, violation, or dispute arising from my vehicle or ride operations, and I irrevocably indemnify and hold harmless Reisen Mobility, its operators, and officers against all claims, damages, or legal proceedings.";

function DocumentSlotCard({
  slot,
  uploaded,
  isUploading,
  required,
  onTriggerUpload,
  onPreview,
}: {
  slot: { type: string; label: string; description: string };
  uploaded?: CaptainDocument;
  isUploading: boolean;
  required?: boolean;
  onTriggerUpload: (docType: string) => void;
  onPreview: (doc: CaptainDocument) => void;
}) {
  const rawStatus = uploaded?.status ?? "not_submitted";
  const badge = statusConfig[rawStatus] ?? statusConfig.pending;

  return (
    <Card
      className={
        required
          ? "flex flex-col justify-between border-2 border-brand-200"
          : "flex flex-col justify-between"
      }
    >
      <CardHeader className="pb-3">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-surface-tertiary text-text-primary">
              <FileText className="h-5 w-5" />
            </div>
            <div>
              <CardTitle className="text-base">{slot.label}</CardTitle>
              <p className="mt-0.5 text-xs text-text-secondary">
                {slot.description}
              </p>
            </div>
          </div>
          <div className="flex flex-col items-end gap-1">
            <Badge variant={badge.variant}>{badge.label}</Badge>
            {required && rawStatus === "not_submitted" && (
              <span className="text-[10px] font-bold uppercase tracking-wider text-brand-600">
                Required
              </span>
            )}
          </div>
        </div>
      </CardHeader>

      <CardContent className="space-y-3">
        {uploaded?.file_name && (
          <div className="flex items-center justify-between gap-2 rounded-lg bg-surface-secondary px-3 py-2 text-xs text-text-muted">
            <span className="truncate">
              File: <strong className="text-text-primary">{uploaded.file_name}</strong>
            </span>
            <button
              type="button"
              onClick={() => onPreview(uploaded)}
              className="inline-flex shrink-0 items-center gap-1 font-semibold text-brand-600 hover:underline"
            >
              <Eye className="h-3.5 w-3.5" />
              View
            </button>
          </div>
        )}

        {rawStatus === "rejected" && uploaded?.rejection_reason && (
          <div className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-800">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-status-error" />
            <span>
              <strong>Rejection Reason:</strong> {uploaded.rejection_reason}
            </span>
          </div>
        )}

        <Button
          variant={rawStatus === "approved" || uploaded ? "outline" : "primary"}
          size="sm"
          className="w-full"
          isLoading={isUploading}
          onClick={() => onTriggerUpload(slot.type)}
          leftIcon={<Upload className="h-4 w-4" />}
        >
          {rawStatus === "not_submitted"
            ? "Upload Document"
            : rawStatus === "rejected"
              ? "Re-upload Document"
              : "Replace Document"}
        </Button>
      </CardContent>
    </Card>
  );
}

export default function CaptainDocumentsPage() {
  const profileQuery = useCaptainProfile();
  const docsQuery = useCaptainDocuments();
  const uploadDoc = useUploadCaptainDocument();
  const saveDeclaration = useSaveCaptainKycDeclaration();

  const fileInputRef = React.useRef<HTMLInputElement | null>(null);
  const activeDocTypeRef = React.useRef<string | null>(null);
  const [activeDocType, setActiveDocType] = React.useState<string | null>(null);
  const [showOptional, setShowOptional] = React.useState(false);

  // License opt-out + no-licence responsibility checkbox + legal indemnity declaration
  const [hasLicense, setHasLicense] = React.useState(true);
  const [noLicenseResponsibilityChecked, setNoLicenseResponsibilityChecked] = React.useState(false);
  const [declarationChecked, setDeclarationChecked] = React.useState(false);

  // Inline Preview state
  const [previewDoc, setPreviewDoc] = React.useState<{
    title: string;
    url: string;
    mimeType: string;
  } | null>(null);
  const [previewLoading, setPreviewLoading] = React.useState(false);

  React.useEffect(() => {
    const p = profileQuery.data;
    if (!p) return;
    setHasLicense(p.has_driving_license ?? true);
    setNoLicenseResponsibilityChecked(
      p.has_driving_license === false &&
        Boolean(p.no_license_statement || p.kyc_declaration_accepted)
    );
    setDeclarationChecked(Boolean(p.kyc_declaration_accepted));
  }, [profileQuery.data]);

  React.useEffect(() => {
    return () => {
      if (previewDoc?.url) URL.revokeObjectURL(previewDoc.url);
    };
  }, [previewDoc]);

  const triggerUpload = (docType: string) => {
    activeDocTypeRef.current = docType;
    setActiveDocType(docType);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
      fileInputRef.current.click();
    }
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    const targetDocType = activeDocTypeRef.current ?? activeDocType;
    e.target.value = "";
    if (!file || !targetDocType) {
      activeDocTypeRef.current = null;
      setActiveDocType(null);
      return;
    }
    try {
      await uploadDoc.mutateAsync({
        documentType: targetDocType,
        file,
      });
    } catch {
      // Handled via uploadDoc.onError toast
    } finally {
      activeDocTypeRef.current = null;
      setActiveDocType(null);
    }
  };

  const handlePreviewDoc = async (doc: CaptainDocument) => {
    setPreviewLoading(true);
    try {
      const blob = await apiClient.getBlob(`/captains/me/documents/${doc.id}/file`);
      const url = URL.createObjectURL(blob);
      setPreviewDoc({
        title: doc.file_name || doc.document_type.replace(/_/g, " "),
        url,
        mimeType: doc.mime_type || blob.type || "image/jpeg",
      });
    } catch (err) {
      toast.error(extractApiErrorMessage(err, "Could not load document preview."));
    } finally {
      setPreviewLoading(false);
    }
  };

  const activeNoLicenseStatement =
    profileQuery.data?.has_driving_license === false && profileQuery.data?.no_license_statement
      ? profileQuery.data.no_license_statement
      : DEFAULT_NO_LICENSE_STATEMENT;

  const handleSaveDeclaration = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!hasLicense && !noLicenseResponsibilityChecked) {
      return;
    }
    await saveDeclaration.mutateAsync({
      has_driving_license: hasLicense,
      no_license_sanction: hasLicense ? null : "SELF_DECLARED_SOLE_RESPONSIBILITY",
      no_license_statement: hasLicense ? null : activeNoLicenseStatement,
      no_license_declaration_accepted: hasLicense ? false : noLicenseResponsibilityChecked,
      kyc_declaration_accepted: declarationChecked,
    });
  };

  if (docsQuery.isLoading || profileQuery.isLoading) {
    return (
      <div className="py-16">
        <LoadingSpinner label="Loading your KYC documents..." />
      </div>
    );
  }

  if (docsQuery.isError) {
    return (
      <Card className="mx-auto max-w-3xl border-red-200 bg-red-50/40">
        <CardContent className="flex flex-col items-center gap-3 py-12 text-center">
          <AlertTriangle className="h-8 w-8 text-status-error" />
          <p className="text-sm font-semibold text-text-primary">
            {extractApiErrorMessage(docsQuery.error)}
          </p>
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              docsQuery.refetch();
              profileQuery.refetch();
            }}
            leftIcon={<RefreshCw className="h-4 w-4" />}
          >
            Retry
          </Button>
        </CardContent>
      </Card>
    );
  }

  const uploadedDocs = docsQuery.data ?? [];
  const aadhaarFrontOk = uploadedDocs.some(
    (d) => d.document_type === "aadhaar_front" && d.status !== "rejected"
  );
  const aadhaarBackOk = uploadedDocs.some(
    (d) => d.document_type === "aadhaar_back" && d.status !== "rejected"
  );
  const dlFrontOk = uploadedDocs.some(
    (d) => d.document_type === "driving_license_front" && d.status !== "rejected"
  );
  const licenceSectionOk = hasLicense
    ? dlFrontOk
    : Boolean(
        profileQuery.data?.has_driving_license === false &&
          profileQuery.data?.no_license_statement &&
          profileQuery.data?.kyc_declaration_accepted
      );
  const declAccepted = Boolean(profileQuery.data?.kyc_declaration_accepted);
  const allReady = aadhaarFrontOk && aadhaarBackOk && licenceSectionOk && declAccepted;

  const canSubmitDeclaration =
    declarationChecked && (hasLicense || noLicenseResponsibilityChecked);

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">
            Captain KYC &amp; Declaration
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Upload Aadhaar Card (Front &amp; Back) and either Driving Licence or confirm the No-Licence sole-responsibility declaration.
          </p>
        </div>

        <Link
          href="/captain"
          className="inline-flex items-center rounded-lg border border-surface-border bg-white px-3.5 py-2 text-xs font-semibold text-text-primary hover:bg-surface-secondary"
        >
          Back to Dashboard
        </Link>
      </div>

      {/* Checklist Status Card */}
      <Card
        className={
          allReady
            ? "border-emerald-200 bg-emerald-50/70"
            : "border-brand-200 bg-brand-50/40"
        }
      >
        <CardContent className="space-y-3 p-4 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              {allReady ? (
                <CheckCircle2 className="h-5 w-5 text-emerald-600" />
              ) : (
                <ShieldCheck className="h-5 w-5 text-brand-600" />
              )}
              <span className="font-semibold text-text-primary">
                {allReady
                  ? "KYC Complete — Ready for Admin Verification"
                  : "Complete all 4 quick steps below for Admin Approval"}
              </span>
            </div>
            <Badge variant={allReady ? "success" : "brand"}>
              {allReady ? "Submitted" : "Action Needed"}
            </Badge>
          </div>

          <div className="grid gap-2 text-xs sm:grid-cols-4">
            <div className="flex items-center gap-1.5 rounded-lg bg-white/80 px-2.5 py-2">
              <CheckCircle2
                className={`h-4 w-4 ${aadhaarFrontOk ? "text-emerald-600" : "text-slate-300"}`}
              />
              <span>1. Aadhaar Front</span>
            </div>
            <div className="flex items-center gap-1.5 rounded-lg bg-white/80 px-2.5 py-2">
              <CheckCircle2
                className={`h-4 w-4 ${aadhaarBackOk ? "text-emerald-600" : "text-slate-300"}`}
              />
              <span>2. Aadhaar Back</span>
            </div>
            <div className="flex items-center gap-1.5 rounded-lg bg-white/80 px-2.5 py-2">
              <CheckCircle2
                className={`h-4 w-4 ${licenceSectionOk ? "text-emerald-600" : "text-slate-300"}`}
              />
              <span>3. {hasLicense ? "Driving Licence" : "No-DL Sanction"}</span>
            </div>
            <div className="flex items-center gap-1.5 rounded-lg bg-white/80 px-2.5 py-2">
              <CheckCircle2
                className={`h-4 w-4 ${declAccepted ? "text-emerald-600" : "text-slate-300"}`}
              />
              <span>4. Declaration</span>
            </div>
          </div>
        </CardContent>
      </Card>

      <input
        ref={fileInputRef}
        type="file"
        accept="image/*,.pdf"
        className="hidden"
        onChange={handleFileChange}
      />

      {/* Step 1: Mandatory Aadhaar Front & Back */}
      <div className="space-y-3">
        <h2 className="text-sm font-bold uppercase tracking-wider text-text-secondary">
          Step 1 • Aadhaar Card Verification (Front &amp; Back Required)
        </h2>
        <div className="grid gap-4 md:grid-cols-2">
          {AADHAAR_SLOTS.map((slot) => (
            <DocumentSlotCard
              key={slot.type}
              slot={slot}
              required
              uploaded={uploadedDocs.find((d) => d.document_type === slot.type)}
              isUploading={uploadDoc.isPending && activeDocType === slot.type}
              onTriggerUpload={triggerUpload}
              onPreview={handlePreviewDoc}
            />
          ))}
        </div>
      </div>

      {/* Step 2: Driving Licence OR Don't Have Licence Option */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-bold uppercase tracking-wider text-text-secondary">
            Step 2 • Driving Licence or Self-Declaration
          </h2>
          <div className="inline-flex rounded-xl border border-surface-border bg-white p-1 text-xs font-semibold">
            <button
              type="button"
              onClick={() => setHasLicense(true)}
              className={
                hasLicense
                  ? "rounded-lg bg-brand-500 px-3 py-1.5 text-white shadow-sm"
                  : "rounded-lg px-3 py-1.5 text-text-secondary hover:text-text-primary"
              }
            >
              I have Driving Licence
            </button>
            <button
              type="button"
              onClick={() => setHasLicense(false)}
              className={
                !hasLicense
                  ? "rounded-lg bg-amber-500 px-3 py-1.5 text-white shadow-sm"
                  : "rounded-lg px-3 py-1.5 text-text-secondary hover:text-text-primary"
              }
            >
              Don&apos;t have Licence?
            </button>
          </div>
        </div>

        {hasLicense ? (
          <div className="grid gap-4 md:grid-cols-2">
            {DRIVING_LICENSE_SLOTS.map((slot, index) => (
              <DocumentSlotCard
                key={slot.type}
                slot={slot}
                required={index === 0}
                uploaded={uploadedDocs.find((d) => d.document_type === slot.type)}
                isUploading={uploadDoc.isPending && activeDocType === slot.type}
                onTriggerUpload={triggerUpload}
                onPreview={handlePreviewDoc}
              />
            ))}
          </div>
        ) : (
          <Card className="border-amber-300 bg-amber-50/50">
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2 text-base text-amber-950">
                <ShieldAlert className="h-5 w-5 text-amber-600" />
                No Driving Licence — Sole Responsibility Declaration
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <p className="text-xs leading-relaxed text-amber-900">
                Proceeding without a Driving Licence upload requires accepting the official responsibility statement below. Tick the required checkbox to confirm.
              </p>
              <div className="rounded-xl border border-amber-200 bg-white p-4 text-xs leading-relaxed text-text-secondary">
                {activeNoLicenseStatement}
              </div>
              <label className="flex cursor-pointer items-start gap-3 rounded-xl border border-amber-300 bg-white p-3.5 text-sm font-medium text-text-primary">
                <input
                  type="checkbox"
                  form="kyc-declaration-form"
                  checked={noLicenseResponsibilityChecked}
                  onChange={(e) => setNoLicenseResponsibilityChecked(e.target.checked)}
                  className="mt-0.5 h-4 w-4 shrink-0 rounded border-amber-500 text-brand-500 focus:ring-brand-500"
                  required={!hasLicense}
                  aria-required={!hasLicense}
                />
                <span>
                  I acknowledge and confirm that I am solely responsible if I operate without providing a Driving Licence. <span className="text-red-600">*</span>
                </span>
              </label>
            </CardContent>
          </Card>
        )}
      </div>

      {/* Step 3: Mandatory Company Protection & Legal Declaration Checkbox */}
      <Card className="border-slate-300 bg-white shadow-sm">
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2 text-base">
            <ShieldCheck className="h-5 w-5 text-brand-500" />
            Step 3 • Legal Indemnity &amp; Authenticity Declaration
          </CardTitle>
        </CardHeader>
        <CardContent>
          <form id="kyc-declaration-form" onSubmit={handleSaveDeclaration} className="space-y-4">
            <div className="rounded-xl border border-surface-border bg-surface-secondary p-4 text-xs leading-relaxed text-text-secondary">
              {DECLARATION_STATEMENT}
            </div>

            <label className="flex cursor-pointer items-start gap-3 rounded-xl border border-brand-200 bg-brand-50/50 p-3.5 text-sm font-medium text-text-primary">
              <input
                type="checkbox"
                checked={declarationChecked}
                onChange={(e) => setDeclarationChecked(e.target.checked)}
                className="mt-0.5 h-4 w-4 rounded border-brand-400 text-brand-500 focus:ring-brand-500"
                required
              />
              <span>
                I have read and accept the above declaration. I confirm my Aadhaar documents{!hasLicense ? " and no-licence sole-responsibility declaration" : " and Driving Licence"} are genuine, and I take sole personal responsibility so Reisen Mobility faces zero liability if any incident occurs.
              </span>
            </label>

            <div className="flex flex-wrap items-center justify-between gap-3">
              {profileQuery.data?.kyc_declaration_accepted_at ? (
                <p className="text-xs text-emerald-700">
                  Accepted on{" "}
                  {new Date(profileQuery.data.kyc_declaration_accepted_at).toLocaleString("en-IN")}
                </p>
              ) : (
                <span className="text-xs text-text-muted">
                  Timestamp &amp; IP will be securely logged for compliance
                </span>
              )}

              <Button
                type="submit"
                disabled={!canSubmitDeclaration}
                isLoading={saveDeclaration.isPending}
              >
                Save Licence Choice &amp; Declaration
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Collapsible Optional Full KYC Section */}
      <div className="space-y-3 pt-2">
        <button
          type="button"
          onClick={() => setShowOptional((prev) => !prev)}
          className="flex w-full items-center justify-between rounded-xl border border-surface-border bg-white px-4 py-3 text-left text-sm font-semibold text-text-primary transition-colors hover:bg-surface-secondary"
        >
          <span>
            Optional Additional Vehicle &amp; KYC Documents (
            {OPTIONAL_DOC_SLOTS.length})
          </span>
          {showOptional ? (
            <ChevronUp className="h-4 w-4 text-text-secondary" />
          ) : (
            <ChevronDown className="h-4 w-4 text-text-secondary" />
          )}
        </button>

        {showOptional && (
          <div className="grid gap-4 md:grid-cols-2">
            {OPTIONAL_DOC_SLOTS.map((slot) => (
              <DocumentSlotCard
                key={slot.type}
                slot={slot}
                uploaded={uploadedDocs.find(
                  (d) => d.document_type === slot.type
                )}
                isUploading={
                  uploadDoc.isPending && activeDocType === slot.type
                }
                onTriggerUpload={triggerUpload}
                onPreview={handlePreviewDoc}
              />
            ))}
          </div>
        )}
      </div>

      {/* Document Preview Modal */}
      <Modal
        open={Boolean(previewDoc) || previewLoading}
        onOpenChange={(open) => {
          if (!open && !previewLoading) {
            if (previewDoc?.url) URL.revokeObjectURL(previewDoc.url);
            setPreviewDoc(null);
          }
        }}
        title={previewDoc?.title || "Document Preview"}
        className="max-w-2xl"
      >
        {previewLoading ? (
          <LoadingSpinner label="Loading uploaded file..." />
        ) : previewDoc ? (
          <div className="space-y-3">
            {previewDoc.mimeType.includes("pdf") ? (
              <iframe
                src={previewDoc.url}
                title={previewDoc.title}
                className="h-[65vh] w-full rounded-lg border border-surface-border"
              />
            ) : (
              <div className="flex justify-center rounded-xl border border-surface-border bg-surface-secondary p-3">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={previewDoc.url}
                  alt={previewDoc.title}
                  className="max-h-[65vh] rounded-lg object-contain"
                />
              </div>
            )}
            <div className="flex justify-end">
              <a
                href={previewDoc.url}
                download={previewDoc.title}
                className="inline-flex items-center gap-1.5 rounded-lg border border-surface-border px-3 py-1.5 text-xs font-semibold text-text-primary hover:bg-surface-secondary"
              >
                Download Copy
              </a>
            </div>
          </div>
        ) : null}
      </Modal>
    </div>
  );
}
