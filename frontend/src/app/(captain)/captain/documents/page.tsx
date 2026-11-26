"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  FileText,
  RefreshCw,
  ShieldCheck,
  Upload,
} from "lucide-react";
import { Badge, type BadgeProps } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import {
  useCaptainDocuments,
  useUploadCaptainDocument,
} from "@/hooks/useCaptain";
import { CaptainDocument } from "@/types";

const MINIMAL_REQUIRED_DOC_SLOTS = [
  {
    type: "driving_license_front",
    label: "Driving Licence (Required — Minimal KYC)",
    description:
      "Upload any clear photo or PDF of your two-wheeler Driving Licence to complete minimal verification.",
  },
] as const;

const OPTIONAL_DOC_SLOTS = [
  {
    type: "profile_photo",
    label: "Captain Profile Photo",
    description: "Clear front-facing selfie for passenger identification",
  },
  {
    type: "aadhaar_front",
    label: "Aadhaar Card (Front)",
    description: "Government identity KYC front side",
  },
  {
    type: "aadhaar_back",
    label: "Aadhaar Card (Back)",
    description: "Address verification side of Aadhaar",
  },
  {
    type: "pan_card",
    label: "PAN Card",
    description: "TDS compliance and bank payouts",
  },
  {
    type: "driving_license_back",
    label: "Driving Licence (Back)",
    description: "Validity & badge details side",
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

function DocumentSlotCard({
  slot,
  uploaded,
  isUploading,
  required,
  onTriggerUpload,
}: {
  slot: { type: string; label: string; description: string };
  uploaded?: CaptainDocument;
  isUploading: boolean;
  required?: boolean;
  onTriggerUpload: (docType: string) => void;
}) {
  const rawStatus = uploaded?.status ?? "not_submitted";
  const badge = statusConfig[rawStatus] ?? statusConfig.pending;

  return (
    <Card
      className={
        required
          ? "flex flex-col justify-between border-2 border-brand-300"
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
          <p className="truncate text-xs text-text-muted">
            Uploaded file: <strong>{uploaded.file_name}</strong>
          </p>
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
          variant={rawStatus === "approved" ? "outline" : "primary"}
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
  const docsQuery = useCaptainDocuments();
  const uploadDoc = useUploadCaptainDocument();

  const fileInputRef = React.useRef<HTMLInputElement | null>(null);
  const [activeDocType, setActiveDocType] = React.useState<string | null>(null);
  const [showOptional, setShowOptional] = React.useState(false);

  const triggerUpload = (docType: string) => {
    setActiveDocType(docType);
    fileInputRef.current?.click();
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !activeDocType) return;
    try {
      await uploadDoc.mutateAsync({
        documentType: activeDocType,
        file,
      });
    } finally {
      e.target.value = "";
      setActiveDocType(null);
    }
  };

  if (docsQuery.isLoading) {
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
            onClick={() => docsQuery.refetch()}
            leftIcon={<RefreshCw className="h-4 w-4" />}
          >
            Retry
          </Button>
        </CardContent>
      </Card>
    );
  }

  const uploadedDocs = docsQuery.data ?? [];
  const minimalUploaded = uploadedDocs.some(
    (d) =>
      d.document_type === "driving_license_front" && d.status !== "rejected"
  );

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">
            Captain KYC Verification
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Streamlined Driving Licence KYC is active. Only 1 required
            document is needed for captain verification.
          </p>
        </div>

        <Link
          href="/captain"
          className="inline-flex items-center rounded-lg border border-surface-border bg-white px-3.5 py-2 text-xs font-semibold text-text-primary hover:bg-surface-secondary"
        >
          Back to Dashboard
        </Link>
      </div>

      {/* Minimal KYC Status Banner */}
      <Card
        className={
          minimalUploaded
            ? "border-green-200 bg-green-50/60"
            : "border-brand-200 bg-brand-50/40"
        }
      >
        <CardContent className="flex flex-wrap items-center justify-between gap-3 p-4 text-sm">
          <div className="flex items-start gap-2.5">
            {minimalUploaded ? (
              <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-status-success" />
            ) : (
              <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-brand-600" />
            )}
            <div>
              <p className="font-semibold text-text-primary">
                {minimalUploaded
                  ? "Minimal KYC Submitted (1 / 1 Required Document)"
                  : "Streamlined KYC Verification (1 Required Document)"}
              </p>
              <p className="text-xs text-text-secondary">
                {minimalUploaded
                  ? "Your Driving Licence is submitted and queued for admin verification."
                  : "Only 1 Driving Licence upload (JPEG, PNG, WebP, or PDF) is required. Additional KYC documents below are optional."}
              </p>
            </div>
          </div>
          <Badge variant={minimalUploaded ? "success" : "brand"}>
            {minimalUploaded ? "1 / 1 Complete" : "0 / 1 Required"}
          </Badge>
        </CardContent>
      </Card>

      <input
        ref={fileInputRef}
        type="file"
        accept="image/*,.pdf"
        className="hidden"
        onChange={handleFileChange}
      />

      {/* Required Minimal KYC Section */}
      <div className="space-y-3">
        <h2 className="text-sm font-bold uppercase tracking-wider text-text-secondary">
          Required Document
        </h2>
        <div className="grid gap-4">
          {MINIMAL_REQUIRED_DOC_SLOTS.map((slot) => (
            <DocumentSlotCard
              key={slot.type}
              slot={slot}
              required
              uploaded={uploadedDocs.find((d) => d.document_type === slot.type)}
              isUploading={uploadDoc.isPending && activeDocType === slot.type}
              onTriggerUpload={triggerUpload}
            />
          ))}
        </div>
      </div>

      {/* Collapsible Optional Full KYC Section */}
      <div className="space-y-3 pt-2">
        <button
          type="button"
          onClick={() => setShowOptional((prev) => !prev)}
          className="flex w-full items-center justify-between rounded-xl border border-surface-border bg-white px-4 py-3 text-left text-sm font-semibold text-text-primary transition-colors hover:bg-surface-secondary"
        >
          <span>
            Optional Additional KYC &amp; Vehicle Documents (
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
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
