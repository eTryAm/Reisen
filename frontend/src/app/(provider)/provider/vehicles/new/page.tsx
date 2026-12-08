"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { VehicleFormEditor } from "@/components/rental/VehicleFormEditor";
import { useCreateProviderVehicle } from "@/hooks/useRentals";

export default function ProviderNewVehiclePage() {
  const router = useRouter();
  const createMut = useCreateProviderVehicle();

  const handleCreate = async (payload: Record<string, unknown>) => {
    const created = await createMut.mutateAsync(payload);
    router.push(`/provider/vehicles/${created.id}?tab=photos`);
  };

  return (
    <div className="max-w-5xl space-y-6">
      <div className="space-y-1">
        <Link
          href="/provider/vehicles"
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-text-secondary hover:text-brand-600"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to My Fleet
        </Link>
        <h1 className="text-2xl font-bold text-text-primary">Add New Rental Vehicle</h1>
        <p className="text-sm text-text-secondary">
          Configure vehicle specs, daily/hourly/weekend pricing, optional driver add-on, and upload
          photos immediately in the next step.
        </p>
      </div>

      <VehicleFormEditor
        isSubmitting={createMut.isPending}
        onSubmit={handleCreate}
        submitLabel="Save Vehicle & Upload Photos"
      />
    </div>
  );
}
