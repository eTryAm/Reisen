"use client";

import * as React from "react";
import { AlertTriangle, PhoneCall, ShieldAlert } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Modal } from "@/components/ui/Modal";
import { useTriggerSOS } from "@/hooks/usePassenger";
import { SOSAlertResponse } from "@/types";
import { toast } from "@/components/ui/Toast";

interface SOSModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  rideRequestId?: string | null;
  latitude?: number | null;
  longitude?: number | null;
}

export function SOSModal({
  open,
  onOpenChange,
  rideRequestId,
  latitude,
  longitude,
}: SOSModalProps) {
  const triggerSOS = useTriggerSOS();
  const [notes, setNotes] = React.useState("");
  const [result, setResult] = React.useState<SOSAlertResponse | null>(null);

  React.useEffect(() => {
    if (!open) {
      setResult(null);
      setNotes("");
    }
  }, [open]);

  const handleConfirmSOS = async () => {
    const res = await triggerSOS.mutateAsync({
      ride_request_id: rideRequestId ?? null,
      latitude: latitude ?? null,
      longitude: longitude ?? null,
      notes: notes.trim() || null,
    });
    setResult(res);
    toast.warning("SOS incident recorded", "Call 112 immediately in a real emergency.");
  };

  return (
    <Modal
      open={open}
      onOpenChange={onOpenChange}
      title="Emergency Safety & SOS"
      description="Log an urgent safety incident or reach emergency services immediately."
    >
      {!result ? (
        <div className="space-y-4">
          <div className="flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 p-3.5 text-xs text-red-900">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-status-error" />
            <div className="space-y-1">
              <p className="font-semibold">
                In immediate danger? Call <strong>112</strong> (National
                Emergency) right away.
              </p>
              <p>
                Triggering SOS below records your location and ride context in
                the Reisen safety log.
              </p>
            </div>
          </div>

          <div className="space-y-1.5">
            <label className="block text-sm font-medium text-text-primary">
              Optional Note
            </label>
            <textarea
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Briefly describe the safety issue..."
              className="w-full rounded-lg border border-surface-border px-3 py-2 text-sm focus-ring"
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <a
              href="tel:112"
              className="inline-flex items-center gap-1.5 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2 text-xs font-bold text-status-error hover:bg-red-100"
            >
              <PhoneCall className="h-3.5 w-3.5" />
              Call 112 Now
            </a>
            <div className="flex gap-2">
              <Button variant="outline" onClick={() => onOpenChange(false)}>
                Cancel
              </Button>
              <Button
                variant="destructive"
                onClick={handleConfirmSOS}
                isLoading={triggerSOS.isPending}
                leftIcon={<ShieldAlert className="h-4 w-4" />}
              >
                Record SOS Alert
              </Button>
            </div>
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-950 space-y-1.5">
            <p className="font-bold">
              {result.alert_delivered
                ? "SOS Alert Dispatched"
                : "SOS Logged (External SMS/Dispatch Not Configured)"}
            </p>
            <p>{result.message}</p>
            <p className="text-amber-800">
              Saved emergency contacts on file: {result.recorded_contacts_count}
            </p>
          </div>

          <div className="space-y-2">
            <p className="text-xs font-semibold uppercase tracking-wider text-text-muted">
              Emergency Helplines
            </p>
            <div className="divide-y divide-surface-border rounded-xl border border-surface-border">
              {result.emergency_helplines.map((line) => (
                <div
                  key={line.name}
                  className="flex items-center justify-between px-4 py-2.5 text-sm"
                >
                  <span className="font-medium text-text-primary">
                    {line.name}
                  </span>
                  <a
                    href={`tel:${line.number}`}
                    className="inline-flex items-center gap-1 font-mono font-bold text-brand-600 hover:underline"
                  >
                    <PhoneCall className="h-3.5 w-3.5" />
                    {line.number}
                  </a>
                </div>
              ))}
            </div>
          </div>

          <div className="flex justify-end">
            <Button onClick={() => onOpenChange(false)}>Close</Button>
          </div>
        </div>
      )}
    </Modal>
  );
}
