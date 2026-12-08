"use client";

import * as React from "react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import {
  ArrowLeft,
  ArrowUp,
  ArrowDown,
  Calendar,
  Camera,
  CheckCircle2,
  ImagePlus,
  RefreshCw,
  Star,
  Trash2,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { VehicleFormEditor } from "@/components/rental/VehicleFormEditor";
import { formatDateTimeLocal } from "@/components/rental/rental-helpers";
import {
  resolveRentalMediaUrl,
  useAddAvailabilityBlock,
  useDeleteAvailabilityBlock,
  useManageVehicleImages,
  useProviderVehicleDetail,
  useToggleProviderVehicleStatus,
  useUpdateProviderVehicle,
  useUploadVehicleImage,
  useVehicleCalendar,
} from "@/hooks/useRentals";
import { RentalVehicleImage } from "@/types/rental";
import { toast } from "@/components/ui/Toast";

const IMAGE_CATEGORIES = [
  { value: "cover", label: "Cover / Front 3/4" },
  { value: "exterior", label: "Exterior" },
  { value: "interior", label: "Interior" },
  { value: "dashboard", label: "Dashboard & Console" },
  { value: "other", label: "Other Detail" },
];

function ProviderVehicleDetailContent() {
  const params = useParams<{ id: string }>();
  const searchParams = useSearchParams();
  const vehicleId = params?.id || "";

  const initialTab = searchParams.get("tab");
  const [tab, setTab] = React.useState<"details" | "photos" | "calendar">(
    initialTab === "photos" ? "photos" : initialTab === "calendar" ? "calendar" : "details"
  );

  const { data: vehicle, isLoading } = useProviderVehicleDetail(vehicleId);
  const { data: calendar } = useVehicleCalendar(vehicleId);

  const updateMut = useUpdateProviderVehicle(vehicleId);
  const statusMut = useToggleProviderVehicleStatus();
  const uploadImgMut = useUploadVehicleImage(vehicleId);
  const imgMgmt = useManageVehicleImages(vehicleId);
  const addBlockMut = useAddAvailabilityBlock(vehicleId);
  const delBlockMut = useDeleteAvailabilityBlock(vehicleId);

  const [uploadCategory, setUploadCategory] = React.useState("exterior");
  const [markAsCover, setMarkAsCover] = React.useState(false);

  const [blockStartLocal, setBlockStartLocal] = React.useState("");
  const [blockEndLocal, setBlockEndLocal] = React.useState("");
  const [blockType, setBlockType] = React.useState<"manual_block" | "maintenance">(
    "manual_block"
  );
  const [blockReason, setBlockReason] = React.useState("");

  if (isLoading || !vehicle) {
    return (
      <div className="flex min-h-[260px] items-center justify-center">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  const orderedImages: RentalVehicleImage[] = [...(vehicle.images || [])].sort(
    (a, b) => a.sort_order - b.sort_order
  );

  const handleUploadImages = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    for (let i = 0; i < files.length; i += 1) {
      await uploadImgMut.mutateAsync({
        file: files[i],
        imageCategory: uploadCategory,
        isCover: (markAsCover || orderedImages.length === 0) && i === 0,
      });
    }
    toast.success("Photos Uploaded");
    setMarkAsCover(false);
  };

  const handleMoveImage = async (index: number, delta: -1 | 1) => {
    const targetIdx = index + delta;
    if (targetIdx < 0 || targetIdx >= orderedImages.length) return;
    const ids = orderedImages.map((img) => img.id);
    const [item] = ids.splice(index, 1);
    ids.splice(targetIdx, 0, item);
    await imgMgmt.reorder.mutateAsync(ids);
  };

  const handleAddBlock = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!blockStartLocal || !blockEndLocal) return;
    const startIso = new Date(blockStartLocal).toISOString();
    const endIso = new Date(blockEndLocal).toISOString();
    if (new Date(endIso) <= new Date(startIso)) {
      toast.error("Block end date must be after start date");
      return;
    }
    await addBlockMut.mutateAsync({
      start_at: startIso,
      end_at: endIso,
      block_type: blockType,
      reason: blockReason.trim() || undefined,
    });
    setBlockStartLocal("");
    setBlockEndLocal("");
    setBlockReason("");
  };

  return (
    <div className="max-w-5xl space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link
            href="/provider/vehicles"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-text-secondary hover:text-brand-600"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to My Fleet
          </Link>
          <div className="mt-1 flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-bold text-text-primary">{vehicle.title}</h1>
            <Badge
              variant={
                vehicle.status === "published"
                  ? "success"
                  : vehicle.status === "suspended"
                  ? "error"
                  : "warning"
              }
            >
              {vehicle.status}
            </Badge>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {vehicle.status !== "suspended" && (
            <Button
              variant={vehicle.status === "published" ? "outline" : "primary"}
              size="sm"
              isLoading={statusMut.isPending}
              onClick={() =>
                statusMut.mutate({
                  vehicleId: vehicle.id,
                  status: vehicle.status === "published" ? "paused" : "published",
                })
              }
            >
              {vehicle.status === "published" ? "Pause Listing" : "Publish Listing"}
            </Button>
          )}
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-surface-border pb-3">
        <button
          type="button"
          onClick={() => setTab("details")}
          className={`rounded-lg px-4 py-2 text-sm font-semibold transition-colors ${
            tab === "details"
              ? "bg-brand-500 text-white"
              : "bg-surface-primary text-text-secondary hover:text-text-primary"
          }`}
        >
          Specs, Pricing & Driver
        </button>
        <button
          type="button"
          onClick={() => setTab("photos")}
          className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-semibold transition-colors ${
            tab === "photos"
              ? "bg-brand-500 text-white"
              : "bg-surface-primary text-text-secondary hover:text-text-primary"
          }`}
        >
          <Camera className="h-4 w-4" />
          Photos ({orderedImages.length})
        </button>
        <button
          type="button"
          onClick={() => setTab("calendar")}
          className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-semibold transition-colors ${
            tab === "calendar"
              ? "bg-brand-500 text-white"
              : "bg-surface-primary text-text-secondary hover:text-text-primary"
          }`}
        >
          <Calendar className="h-4 w-4" />
          Availability Calendar ({calendar?.blocks.length || 0} blocks)
        </button>
      </div>

      {tab === "details" && (
        <VehicleFormEditor
          initialVehicle={vehicle}
          isSubmitting={updateMut.isPending}
          onSubmit={async (payload) => {
            await updateMut.mutateAsync(payload);
          }}
          submitLabel="Save Vehicle Changes"
        />
      )}

      {tab === "photos" && (
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <ImagePlus className="h-5 w-5 text-brand-500" />
                Upload Car Photos
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 items-end">
                <div className="space-y-1.5">
                  <label className="text-xs font-semibold text-text-secondary">
                    Photo Category
                  </label>
                  <select
                    value={uploadCategory}
                    onChange={(e) => setUploadCategory(e.target.value)}
                    className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
                  >
                    {IMAGE_CATEGORIES.map((c) => (
                      <option key={c.value} value={c.value}>
                        {c.label}
                      </option>
                    ))}
                  </select>
                </div>

                <label className="flex cursor-pointer items-center gap-2 text-sm font-medium pb-2">
                  <input
                    type="checkbox"
                    checked={markAsCover}
                    onChange={(e) => setMarkAsCover(e.target.checked)}
                    className="h-4 w-4 rounded border-surface-border text-brand-500"
                  />
                  <span>Set first photo as Cover</span>
                </label>

                <label className="inline-flex h-10 cursor-pointer items-center justify-center gap-2 rounded-lg bg-brand-500 px-4 text-sm font-semibold text-white hover:bg-brand-600">
                  <ImagePlus className="h-4 w-4" />
                  <span>{uploadImgMut.isPending ? "Uploading..." : "Select Photos"}</span>
                  <input
                    type="file"
                    multiple
                    accept="image/jpeg,image/png,image/webp"
                    disabled={uploadImgMut.isPending}
                    className="hidden"
                    onChange={(e) => {
                      handleUploadImages(e.target.files);
                      e.target.value = "";
                    }}
                  />
                </label>
              </div>
              <p className="text-xs text-text-muted">
                Images are automatically resized & optimized into WebP format and served fast without
                bloat.
              </p>
            </CardContent>
          </Card>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {orderedImages.map((img, idx) => {
              const url = resolveRentalMediaUrl(img.thumb_url || img.url);
              return (
                <Card key={img.id} className="overflow-hidden">
                  <div className="relative aspect-[16/10] bg-surface-secondary">
                    {url && (
                      /* eslint-disable-next-line @next/next/no-img-element */
                      <img src={url} alt={img.file_name} className="h-full w-full object-cover" />
                    )}
                    <div className="absolute left-2 top-2 flex gap-1">
                      <Badge variant="dark" className="capitalize">
                        {img.image_category}
                      </Badge>
                      {img.is_cover && (
                        <Badge variant="brand">
                          <Star className="h-3 w-3" /> Cover
                        </Badge>
                      )}
                      {img.is_hidden_by_admin && <Badge variant="error">Hidden by Admin</Badge>}
                    </div>
                  </div>
                  <CardContent className="p-3 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-1">
                      <div className="flex items-center gap-1">
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          disabled={idx === 0 || imgMgmt.reorder.isPending}
                          onClick={() => handleMoveImage(idx, -1)}
                        >
                          <ArrowUp className="h-3.5 w-3.5" />
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          disabled={idx === orderedImages.length - 1 || imgMgmt.reorder.isPending}
                          onClick={() => handleMoveImage(idx, 1)}
                        >
                          <ArrowDown className="h-3.5 w-3.5" />
                        </Button>
                      </div>

                      <div className="flex items-center gap-1">
                        {!img.is_cover && (
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            onClick={() => imgMgmt.setCover.mutate({ imageId: img.id })}
                          >
                            Set Cover
                          </Button>
                        )}
                        <label className="inline-flex h-8 cursor-pointer items-center rounded-lg border border-surface-border px-2.5 text-xs font-medium hover:bg-surface-secondary">
                          <RefreshCw className="h-3.5 w-3.5" />
                          <input
                            type="file"
                            accept="image/jpeg,image/png,image/webp"
                            className="hidden"
                            onChange={(e) => {
                              const f = e.target.files?.[0];
                              if (f) imgMgmt.replace.mutate({ imageId: img.id, file: f });
                              e.target.value = "";
                            }}
                          />
                        </label>
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          className="text-red-600 hover:bg-red-50"
                          onClick={() => imgMgmt.remove.mutate(img.id)}
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </Button>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </div>
      )}

      {tab === "calendar" && (
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Block Maintenance or Manual Dates</CardTitle>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleAddBlock} className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4 items-end">
                <Input
                  label="Block Start"
                  type="datetime-local"
                  required
                  value={blockStartLocal}
                  onChange={(e) => setBlockStartLocal(e.target.value)}
                />
                <Input
                  label="Block End"
                  type="datetime-local"
                  required
                  value={blockEndLocal}
                  onChange={(e) => setBlockEndLocal(e.target.value)}
                />
                <div className="space-y-1.5">
                  <label className="block text-sm font-medium text-text-primary">Block Type</label>
                  <select
                    value={blockType}
                    onChange={(e) =>
                      setBlockType(e.target.value as "manual_block" | "maintenance")
                    }
                    className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
                  >
                    <option value="manual_block">Manual Unavailable Block</option>
                    <option value="maintenance">Scheduled Maintenance</option>
                  </select>
                </div>
                <Input
                  label="Reason / Note"
                  value={blockReason}
                  onChange={(e) => setBlockReason(e.target.value)}
                  placeholder="Servicing / Offline rental"
                />
                <div className="sm:col-span-2 lg:col-span-4 flex justify-end">
                  <Button type="submit" isLoading={addBlockMut.isPending}>
                    Block Dates on Calendar
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>

          <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Active Unavailable Blocks</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2.5 text-xs">
                {!calendar || calendar.blocks.length === 0 ? (
                  <p className="text-text-muted">No manual blocks active.</p>
                ) : (
                  calendar.blocks.map((blk) => (
                    <div
                      key={blk.id}
                      className="flex items-center justify-between gap-3 rounded-xl border border-surface-border p-3"
                    >
                      <div>
                        <p className="font-semibold text-text-primary">
                          {formatDateTimeLocal(blk.start_at)} → {formatDateTimeLocal(blk.end_at)}
                        </p>
                        <p className="text-text-secondary">
                          {blk.block_type.replace(/_/g, " ")}
                          {blk.reason ? ` · ${blk.reason}` : ""}
                        </p>
                      </div>
                      <Button
                        variant="outline"
                        size="sm"
                        isLoading={delBlockMut.isPending}
                        onClick={() => delBlockMut.mutate(blk.id)}
                      >
                        Unblock
                      </Button>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-base flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  Confirmed Reservations on This Car
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2.5 text-xs">
                {!calendar || calendar.bookings.length === 0 ? (
                  <p className="text-text-muted">No confirmed bookings currently scheduled.</p>
                ) : (
                  calendar.bookings.map((bk) => (
                    <div
                      key={bk.id}
                      className="flex items-center justify-between gap-2 rounded-xl border border-surface-border bg-surface-secondary p-3"
                    >
                      <div>
                        <p className="font-mono font-bold text-text-primary">{bk.booking_code}</p>
                        <p className="text-text-primary">{bk.customer_name}</p>
                        <p className="text-text-secondary">
                          {formatDateTimeLocal(bk.start_at)} → {formatDateTimeLocal(bk.end_at)}
                        </p>
                      </div>
                      <Badge variant="info">{bk.status.replace(/_/g, " ")}</Badge>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}

export default function ProviderVehicleDetailPage() {
  return (
    <React.Suspense
      fallback={
        <div className="flex min-h-[260px] items-center justify-center">
          <LoadingSpinner size="lg" />
        </div>
      }
    >
      <ProviderVehicleDetailContent />
    </React.Suspense>
  );
}
