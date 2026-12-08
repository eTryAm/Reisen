"use client";

import * as React from "react";
import { Car, IndianRupee, Plus, Trash2, UserCheck } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import {
  RentalDriverChargeType,
  RentalExtraChargeItem,
  RentalSeasonalRule,
  RentalVehicle,
  RentalVehicleCategory,
} from "@/types/rental";
import { useRentalCities } from "@/hooks/useRentals";
import { RENTAL_CATEGORY_OPTIONS } from "./rental-helpers";
import { formatINR } from "@/lib/utils";
import { toast } from "@/components/ui/Toast";

interface VehicleFormEditorProps {
  initialVehicle?: RentalVehicle;
  isSubmitting: boolean;
  onSubmit: (payload: Record<string, unknown>) => Promise<void>;
  submitLabel?: string;
}

const WEEKDAY_OPTIONS = [
  { value: 0, label: "Mon" },
  { value: 1, label: "Tue" },
  { value: 2, label: "Wed" },
  { value: 3, label: "Thu" },
  { value: 4, label: "Fri" },
  { value: 5, label: "Sat" },
  { value: 6, label: "Sun" },
];

export function VehicleFormEditor({
  initialVehicle,
  isSubmitting,
  onSubmit,
  submitLabel = "Save Vehicle",
}: VehicleFormEditorProps) {
  const { data: cities = [] } = useRentalCities();

  const [cityId, setCityId] = React.useState(initialVehicle?.city_id || "");
  const [title, setTitle] = React.useState(initialVehicle?.title || "");
  const [manufacturer, setManufacturer] = React.useState(initialVehicle?.manufacturer || "");
  const [model, setModel] = React.useState(initialVehicle?.model || "");
  const [variant, setVariant] = React.useState(initialVehicle?.variant || "");
  const [modelYear, setModelYear] = React.useState(
    initialVehicle?.model_year ? String(initialVehicle.model_year) : "2024"
  );
  const [vehicleCategory, setVehicleCategory] = React.useState<RentalVehicleCategory>(
    initialVehicle?.vehicle_category || "hatchback"
  );
  const [color, setColor] = React.useState(initialVehicle?.color || "");
  const [registrationNumber, setRegistrationNumber] = React.useState(
    initialVehicle?.registration_number || ""
  );
  const [seatingCapacity, setSeatingCapacity] = React.useState(
    String(initialVehicle?.seating_capacity || 5)
  );
  const [luggageCapacity, setLuggageCapacity] = React.useState(
    initialVehicle?.luggage_capacity || "2 Large Bags"
  );
  const [transmission, setTransmission] = React.useState<"manual" | "automatic">(
    initialVehicle?.transmission || "manual"
  );
  const [fuelType, setFuelType] = React.useState<
    "petrol" | "diesel" | "cng" | "electric" | "hybrid"
  >(initialVehicle?.fuel_type || "petrol");
  const [hasAc, setHasAc] = React.useState(initialVehicle?.has_ac ?? true);
  const [mileageInfo, setMileageInfo] = React.useState(initialVehicle?.mileage_info || "");
  const [description, setDescription] = React.useState(initialVehicle?.description || "");

  // Driver & mode configuration
  const [supportsSelfDrive, setSupportsSelfDrive] = React.useState(
    initialVehicle?.supports_self_drive ?? true
  );
  const [supportsWithDriver, setSupportsWithDriver] = React.useState(
    initialVehicle?.supports_with_driver ?? false
  );
  const [driverAvailable, setDriverAvailable] = React.useState(
    initialVehicle?.driver_available ?? false
  );
  const [driverChargeRs, setDriverChargeRs] = React.useState(
    initialVehicle?.driver_charge_paise ? String(initialVehicle.driver_charge_paise / 100) : "0"
  );
  const [driverChargeType, setDriverChargeType] = React.useState<RentalDriverChargeType>(
    initialVehicle?.driver_charge_type || "per_day"
  );
  const [driverHours, setDriverHours] = React.useState(
    initialVehicle?.driver_availability_hours || ""
  );
  const [driverTerms, setDriverTerms] = React.useState(initialVehicle?.driver_terms || "");

  // Pricing configuration
  const p = initialVehicle?.pricing;
  const [hourlyRateRs, setHourlyRateRs] = React.useState(
    p?.hourly_rate_paise ? String(p.hourly_rate_paise / 100) : ""
  );
  const [dailyRateRs, setDailyRateRs] = React.useState(
    p?.daily_rate_paise ? String(p.daily_rate_paise / 100) : "1500"
  );
  const [weeklyRateRs, setWeeklyRateRs] = React.useState(
    p?.weekly_rate_paise ? String(p.weekly_rate_paise / 100) : ""
  );
  const [weekendRateRs, setWeekendRateRs] = React.useState(
    p?.weekend_rate_paise ? String(p.weekend_rate_paise / 100) : ""
  );
  const [weekendDays, setWeekendDays] = React.useState<number[]>(p?.weekend_days || [5, 6]);
  const [includedKmDay, setIncludedKmDay] = React.useState(
    p?.included_km_per_day ? String(p.included_km_per_day) : "250"
  );
  const [extraKmRs, setExtraKmRs] = React.useState(
    p?.extra_km_charge_paise ? String(p.extra_km_charge_paise / 100) : "12"
  );
  const [depositRs, setDepositRs] = React.useState(
    p?.security_deposit_paise ? String(p.security_deposit_paise / 100) : "3000"
  );
  const [taxPercent, setTaxPercent] = React.useState(
    p?.tax_percent !== undefined ? String(p.tax_percent) : "0"
  );
  const [extraCharges, setExtraCharges] = React.useState<RentalExtraChargeItem[]>(
    p?.extra_charges || []
  );
  const [seasonalRules, setSeasonalRules] = React.useState<RentalSeasonalRule[]>(
    p?.seasonal_rules || []
  );

  // Policies & handover
  const [pickupAddress, setPickupAddress] = React.useState(
    initialVehicle?.pickup_location_address || ""
  );
  const [pickupInstructions, setPickupInstructions] = React.useState(
    initialVehicle?.pickup_drop_instructions || ""
  );
  const [cancellationPolicy, setCancellationPolicy] = React.useState(
    initialVehicle?.cancellation_policy || ""
  );
  const [rentalTerms, setRentalTerms] = React.useState(initialVehicle?.rental_terms || "");
  const [publishOnCreate, setPublishOnCreate] = React.useState(false);

  React.useEffect(() => {
    if (!cityId && cities.length > 0) {
      setCityId(cities[0].id);
    }
  }, [cities, cityId]);

  const previewDailyPaise = Math.max(0, Math.round((Number(dailyRateRs) || 0) * 100));
  const previewDriverPaise =
    supportsWithDriver && driverAvailable
      ? Math.max(0, Math.round((Number(driverChargeRs) || 0) * 100))
      : 0;
  const previewDepositPaise = Math.max(0, Math.round((Number(depositRs) || 0) * 100));
  const previewTaxPct = Math.max(0, Number(taxPercent) || 0);
  const previewOneDayRental = Math.round(
    (previewDailyPaise + previewDriverPaise) * (1 + previewTaxPct / 100)
  );

  const toggleWeekendDay = (d: number) => {
    setWeekendDays((prev) =>
      prev.includes(d) ? prev.filter((x) => x !== d) : [...prev, d].sort()
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!supportsSelfDrive && !supportsWithDriver) {
      toast.error("Enable at least one rental mode (Self-Drive or With Driver)");
      return;
    }

    const dailyPaise = Math.round(Number(dailyRateRs) * 100);
    if (!Number.isFinite(dailyPaise) || dailyPaise < 1000) {
      toast.error("Daily rate must be at least ₹10");
      return;
    }

    const payload: Record<string, unknown> = {
      city_id: cityId || undefined,
      title: title.trim(),
      manufacturer: manufacturer.trim(),
      model: model.trim(),
      variant: variant.trim() || undefined,
      model_year: modelYear ? Number(modelYear) : undefined,
      vehicle_category: vehicleCategory,
      color: color.trim() || undefined,
      registration_number: registrationNumber.trim() || undefined,
      seating_capacity: Number(seatingCapacity) || 5,
      luggage_capacity: luggageCapacity.trim() || undefined,
      transmission,
      fuel_type: fuelType,
      has_ac: hasAc,
      mileage_info: mileageInfo.trim() || undefined,
      description: description.trim() || undefined,

      supports_self_drive: supportsSelfDrive,
      supports_with_driver: supportsWithDriver,
      driver_available: supportsWithDriver ? driverAvailable : false,
      driver_charge_paise: Math.max(0, Math.round((Number(driverChargeRs) || 0) * 100)),
      driver_charge_type: driverChargeType,
      driver_availability_hours: driverHours.trim() || undefined,
      driver_terms: driverTerms.trim() || undefined,

      pickup_location_address: pickupAddress.trim(),
      pickup_drop_instructions: pickupInstructions.trim() || undefined,
      cancellation_policy: cancellationPolicy.trim() || undefined,
      rental_terms: rentalTerms.trim() || undefined,
      ...(!initialVehicle ? { publish: publishOnCreate } : {}),

      pricing: {
        hourly_rate_paise: hourlyRateRs ? Math.round(Number(hourlyRateRs) * 100) : null,
        daily_rate_paise: dailyPaise,
        weekly_rate_paise: weeklyRateRs ? Math.round(Number(weeklyRateRs) * 100) : null,
        weekend_rate_paise: weekendRateRs ? Math.round(Number(weekendRateRs) * 100) : null,
        weekend_days: weekendDays,
        seasonal_rules: seasonalRules.filter((r) => r.label && r.start_date && r.end_date),
        peak_date_rules: [],
        included_km_per_day: includedKmDay ? Number(includedKmDay) : null,
        extra_km_charge_paise: Math.max(0, Math.round((Number(extraKmRs) || 0) * 100)),
        security_deposit_paise: previewDepositPaise,
        tax_percent: previewTaxPct,
        extra_charges: extraCharges.filter((ec) => ec.label.trim().length > 0),
      },
    };

    await onSubmit(payload);
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-6">
      {/* Vehicle Core Identity & Specs */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Car className="h-5 w-5 text-brand-500" />
            Vehicle Details & Specifications
          </CardTitle>
        </CardHeader>
        <CardContent className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div className="sm:col-span-2 lg:col-span-2">
            <Input
              label="Listing Title"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Hyundai Creta SX Automatic 2024"
            />
          </div>

          <div className="space-y-1.5">
            <label className="block text-sm font-medium text-text-primary">Operational City</label>
            <select
              required
              value={cityId}
              onChange={(e) => setCityId(e.target.value)}
              className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
            >
              <option value="">Select city</option>
              {cities.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}, {c.state}
                </option>
              ))}
            </select>
          </div>

          <Input
            label="Manufacturer"
            required
            value={manufacturer}
            onChange={(e) => setManufacturer(e.target.value)}
            placeholder="e.g. Hyundai"
          />
          <Input
            label="Model"
            required
            value={model}
            onChange={(e) => setModel(e.target.value)}
            placeholder="e.g. Creta"
          />
          <Input
            label="Variant (optional)"
            value={variant}
            onChange={(e) => setVariant(e.target.value)}
            placeholder="e.g. SX (O)"
          />

          <div className="space-y-1.5">
            <label className="block text-sm font-medium text-text-primary">Category</label>
            <select
              value={vehicleCategory}
              onChange={(e) => setVehicleCategory(e.target.value as RentalVehicleCategory)}
              className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
            >
              {RENTAL_CATEGORY_OPTIONS.map((c) => (
                <option key={c.value} value={c.value}>
                  {c.label}
                </option>
              ))}
            </select>
          </div>

          <Input
            label="Model Year"
            type="number"
            min={1995}
            max={2035}
            value={modelYear}
            onChange={(e) => setModelYear(e.target.value)}
          />
          <Input
            label="Registration Plate (Private)"
            value={registrationNumber}
            onChange={(e) => setRegistrationNumber(e.target.value.toUpperCase())}
            placeholder="DL 01 AB 4321"
            helperText="Full plate is masked for public listings"
          />

          <div className="space-y-1.5">
            <label className="block text-sm font-medium text-text-primary">Transmission</label>
            <select
              value={transmission}
              onChange={(e) => setTransmission(e.target.value as "manual" | "automatic")}
              className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
            >
              <option value="manual">Manual</option>
              <option value="automatic">Automatic</option>
            </select>
          </div>

          <div className="space-y-1.5">
            <label className="block text-sm font-medium text-text-primary">Fuel Type</label>
            <select
              value={fuelType}
              onChange={(e) =>
                setFuelType(
                  e.target.value as "petrol" | "diesel" | "cng" | "electric" | "hybrid"
                )
              }
              className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
            >
              <option value="petrol">Petrol</option>
              <option value="diesel">Diesel</option>
              <option value="cng">CNG</option>
              <option value="electric">Electric</option>
              <option value="hybrid">Hybrid</option>
            </select>
          </div>

          <Input
            label="Seating Capacity"
            type="number"
            min={2}
            max={15}
            value={seatingCapacity}
            onChange={(e) => setSeatingCapacity(e.target.value)}
          />

          <Input
            label="Color"
            value={color}
            onChange={(e) => setColor(e.target.value)}
            placeholder="e.g. Pearl White"
          />
          <Input
            label="Luggage Capacity"
            value={luggageCapacity}
            onChange={(e) => setLuggageCapacity(e.target.value)}
            placeholder="e.g. 2 Large Suitcases"
          />
          <Input
            label="Mileage Info"
            value={mileageInfo}
            onChange={(e) => setMileageInfo(e.target.value)}
            placeholder="e.g. ~18 km/l"
          />

          <div className="flex items-center pt-5">
            <label className="flex cursor-pointer items-center gap-2 text-sm font-medium">
              <input
                type="checkbox"
                checked={hasAc}
                onChange={(e) => setHasAc(e.target.checked)}
                className="h-4 w-4 rounded border-surface-border text-brand-500"
              />
              <span>Air Conditioning (AC)</span>
            </label>
          </div>

          <div className="sm:col-span-2 lg:col-span-3 space-y-1.5">
            <label className="block text-sm font-medium text-text-primary">
              Description for Customers
            </label>
            <textarea
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Highlight cleanliness, infotainment, highway comfort, safety features..."
              className="w-full rounded-lg border border-surface-border bg-surface-primary px-3 py-2 text-sm focus-ring"
            />
          </div>
        </CardContent>
      </Card>

      {/* Independent Driver / Mode Support */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <UserCheck className="h-5 w-5 text-brand-500" />
            Rental Modes & Optional Driver Configuration
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap gap-6 text-sm">
            <label className="flex cursor-pointer items-center gap-2 font-medium">
              <input
                type="checkbox"
                checked={supportsSelfDrive}
                onChange={(e) => setSupportsSelfDrive(e.target.checked)}
                className="h-4 w-4 rounded border-surface-border text-brand-500"
              />
              <span>Offer Self-Drive</span>
            </label>
            <label className="flex cursor-pointer items-center gap-2 font-medium">
              <input
                type="checkbox"
                checked={supportsWithDriver}
                onChange={(e) => {
                  setSupportsWithDriver(e.target.checked);
                  if (!e.target.checked) setDriverAvailable(false);
                }}
                className="h-4 w-4 rounded border-surface-border text-brand-500"
              />
              <span>Support Chauffeur / With-Driver Rentals</span>
            </label>
            {supportsWithDriver && (
              <label className="flex cursor-pointer items-center gap-2 font-medium text-brand-700">
                <input
                  type="checkbox"
                  checked={driverAvailable}
                  onChange={(e) => setDriverAvailable(e.target.checked)}
                  className="h-4 w-4 rounded border-surface-border text-brand-500"
                />
                <span>Driver Currently Available for New Bookings</span>
              </label>
            )}
          </div>

          {supportsWithDriver && (
            <div className="grid grid-cols-1 gap-4 rounded-xl border border-surface-border bg-surface-secondary p-4 sm:grid-cols-3">
              <Input
                label="Driver Charge (₹)"
                type="number"
                min={0}
                value={driverChargeRs}
                onChange={(e) => setDriverChargeRs(e.target.value)}
              />
              <div className="space-y-1.5">
                <label className="block text-sm font-medium text-text-primary">
                  Driver Billing Unit
                </label>
                <select
                  value={driverChargeType}
                  onChange={(e) => setDriverChargeType(e.target.value as RentalDriverChargeType)}
                  className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
                >
                  <option value="per_day">Per Day</option>
                  <option value="per_booking">Flat Per Booking</option>
                  <option value="per_hour">Per Hour</option>
                </select>
              </div>
              <Input
                label="Driver Duty Hours (optional)"
                value={driverHours}
                onChange={(e) => setDriverHours(e.target.value)}
                placeholder="e.g. 8:00 AM - 10:00 PM"
              />
              <div className="sm:col-span-3">
                <Input
                  label="Driver Terms / Night Bata Note"
                  value={driverTerms}
                  onChange={(e) => setDriverTerms(e.target.value)}
                  placeholder="e.g. Outstation night allowance ₹300 after 11 PM"
                />
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Independent Pricing & Deposit */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <IndianRupee className="h-5 w-5 text-brand-500" />
            Pricing, Weekend Rates, Taxes & Security Deposit
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-5">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Input
              label="Daily Rate (₹) *"
              type="number"
              required
              min={10}
              value={dailyRateRs}
              onChange={(e) => setDailyRateRs(e.target.value)}
            />
            <Input
              label="Hourly Rate (₹, optional)"
              type="number"
              min={1}
              value={hourlyRateRs}
              onChange={(e) => setHourlyRateRs(e.target.value)}
              placeholder="Short trips < 24h"
            />
            <Input
              label="Weekly Rate (₹, optional)"
              type="number"
              min={10}
              value={weeklyRateRs}
              onChange={(e) => setWeeklyRateRs(e.target.value)}
              placeholder="7-day block price"
            />
            <Input
              label="Weekend Daily Rate (₹)"
              type="number"
              min={10}
              value={weekendRateRs}
              onChange={(e) => setWeekendRateRs(e.target.value)}
              placeholder="Optional surge"
            />
          </div>

          <div className="space-y-1.5">
            <label className="block text-xs font-semibold text-text-secondary">
              Weekend Days Applied
            </label>
            <div className="flex flex-wrap gap-2">
              {WEEKDAY_OPTIONS.map((d) => (
                <button
                  key={d.value}
                  type="button"
                  onClick={() => toggleWeekendDay(d.value)}
                  className={`rounded-lg border px-3 py-1 text-xs font-semibold ${
                    weekendDays.includes(d.value)
                      ? "border-brand-500 bg-brand-50 text-brand-700"
                      : "border-surface-border bg-surface-primary text-text-secondary"
                  }`}
                >
                  {d.label}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Input
              label="Security Deposit (₹)"
              type="number"
              min={0}
              value={depositRs}
              onChange={(e) => setDepositRs(e.target.value)}
              helperText="Refundable separately from fare"
            />
            <Input
              label="Tax / GST (%)"
              type="number"
              step="0.5"
              min={0}
              max={50}
              value={taxPercent}
              onChange={(e) => setTaxPercent(e.target.value)}
            />
            <Input
              label="Included KM / Day"
              type="number"
              min={0}
              value={includedKmDay}
              onChange={(e) => setIncludedKmDay(e.target.value)}
            />
            <Input
              label="Extra KM Charge (₹/km)"
              type="number"
              min={0}
              value={extraKmRs}
              onChange={(e) => setExtraKmRs(e.target.value)}
            />
          </div>

          {/* Extra Charges */}
          <div className="space-y-2 border-t border-surface-border pt-4">
            <div className="flex items-center justify-between">
              <span className="text-sm font-semibold text-text-primary">
                Optional Fixed Extra Fees (e.g. Washing, FASTag)
              </span>
              <Button
                type="button"
                variant="outline"
                size="sm"
                leftIcon={<Plus className="h-3.5 w-3.5" />}
                onClick={() =>
                  setExtraCharges((prev) => [
                    ...prev,
                    { label: "", amount_paise: 0, charge_type: "per_booking" },
                  ])
                }
              >
                Add Fee
              </Button>
            </div>
            {extraCharges.map((ec, idx) => (
              <div key={idx} className="grid grid-cols-1 gap-2 sm:grid-cols-12 items-center">
                <input
                  type="text"
                  placeholder="Fee label"
                  value={ec.label}
                  onChange={(e) =>
                    setExtraCharges((prev) =>
                      prev.map((row, i) => (i === idx ? { ...row, label: e.target.value } : row))
                    )
                  }
                  className="h-9 sm:col-span-5 rounded-lg border border-surface-border px-3 text-sm"
                />
                <input
                  type="number"
                  min={0}
                  placeholder="Amount ₹"
                  value={ec.amount_paise / 100}
                  onChange={(e) =>
                    setExtraCharges((prev) =>
                      prev.map((row, i) =>
                        i === idx
                          ? { ...row, amount_paise: Math.max(0, Math.round(Number(e.target.value) * 100)) }
                          : row
                      )
                    )
                  }
                  className="h-9 sm:col-span-3 rounded-lg border border-surface-border px-3 text-sm"
                />
                <select
                  value={ec.charge_type}
                  onChange={(e) =>
                    setExtraCharges((prev) =>
                      prev.map((row, i) =>
                        i === idx
                          ? { ...row, charge_type: e.target.value as "per_booking" | "per_day" }
                          : row
                      )
                    )
                  }
                  className="h-9 sm:col-span-3 rounded-lg border border-surface-border px-2 text-sm"
                >
                  <option value="per_booking">Per Booking</option>
                  <option value="per_day">Per Day</option>
                </select>
                <button
                  type="button"
                  onClick={() => setExtraCharges((prev) => prev.filter((_, i) => i !== idx))}
                  className="sm:col-span-1 inline-flex justify-center text-red-500 hover:text-red-700"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>

          {/* Seasonal Overrides */}
          <div className="space-y-2 border-t border-surface-border pt-4">
            <div className="flex items-center justify-between">
              <span className="text-sm font-semibold text-text-primary">
                Seasonal / Festival Date Pricing Rules (optional)
              </span>
              <Button
                type="button"
                variant="outline"
                size="sm"
                leftIcon={<Plus className="h-3.5 w-3.5" />}
                onClick={() =>
                  setSeasonalRules((prev) => [
                    ...prev,
                    {
                      label: "Peak Season",
                      start_date: "",
                      end_date: "",
                      daily_rate_paise: previewDailyPaise,
                    },
                  ])
                }
              >
                Add Rule
              </Button>
            </div>
            {seasonalRules.map((rule, idx) => (
              <div key={idx} className="grid grid-cols-1 gap-2 sm:grid-cols-12 items-center">
                <input
                  type="text"
                  placeholder="Label"
                  value={rule.label}
                  onChange={(e) =>
                    setSeasonalRules((prev) =>
                      prev.map((r, i) => (i === idx ? { ...r, label: e.target.value } : r))
                    )
                  }
                  className="h-9 sm:col-span-3 rounded-lg border border-surface-border px-2 text-xs"
                />
                <input
                  type="date"
                  value={rule.start_date}
                  onChange={(e) =>
                    setSeasonalRules((prev) =>
                      prev.map((r, i) => (i === idx ? { ...r, start_date: e.target.value } : r))
                    )
                  }
                  className="h-9 sm:col-span-3 rounded-lg border border-surface-border px-2 text-xs"
                />
                <input
                  type="date"
                  value={rule.end_date}
                  onChange={(e) =>
                    setSeasonalRules((prev) =>
                      prev.map((r, i) => (i === idx ? { ...r, end_date: e.target.value } : r))
                    )
                  }
                  className="h-9 sm:col-span-3 rounded-lg border border-surface-border px-2 text-xs"
                />
                <input
                  type="number"
                  min={10}
                  placeholder="₹/day"
                  value={(rule.daily_rate_paise || 0) / 100}
                  onChange={(e) =>
                    setSeasonalRules((prev) =>
                      prev.map((r, i) =>
                        i === idx
                          ? {
                              ...r,
                              daily_rate_paise: Math.max(0, Math.round(Number(e.target.value) * 100)),
                            }
                          : r
                      )
                    )
                  }
                  className="h-9 sm:col-span-2 rounded-lg border border-surface-border px-2 text-xs"
                />
                <button
                  type="button"
                  onClick={() => setSeasonalRules((prev) => prev.filter((_, i) => i !== idx))}
                  className="sm:col-span-1 inline-flex justify-center text-red-500 hover:text-red-700"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>

          {/* Live Customer Quote Preview */}
          <div className="rounded-xl border border-brand-200 bg-brand-50/70 p-4 text-xs text-brand-950 space-y-1">
            <p className="font-bold text-sm">1-Day Customer Estimate Preview</p>
            <p>
              Rental Total (incl. tax{previewDriverPaise > 0 ? " + driver" : ""}):{" "}
              <strong>{formatINR(previewOneDayRental)}</strong>
            </p>
            <p>
              Separate Refundable Security Deposit:{" "}
              <strong>{formatINR(previewDepositPaise)}</strong>
            </p>
          </div>
        </CardContent>
      </Card>

      {/* Pickup & Policies */}
      <Card>
        <CardHeader>
          <CardTitle>Pickup Location & Rental Policies</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <Input
            label="Pickup Location / Garage Address *"
            required
            value={pickupAddress}
            onChange={(e) => setPickupAddress(e.target.value)}
            placeholder="Full landmark address where customers pick up keys"
          />
          <Input
            label="Handover Instructions (optional)"
            value={pickupInstructions}
            onChange={(e) => setPickupInstructions(e.target.value)}
            placeholder="Carry original Driving License & Aadhaar card"
          />
          <Input
            label="Vehicle Cancellation Policy Override (optional)"
            value={cancellationPolicy}
            onChange={(e) => setCancellationPolicy(e.target.value)}
          />
          <Input
            label="Additional Rental Terms (optional)"
            value={rentalTerms}
            onChange={(e) => setRentalTerms(e.target.value)}
            placeholder="Fuel-to-fuel return policy, speed limit, etc."
          />

          {!initialVehicle && (
            <label className="flex cursor-pointer items-center gap-2 text-sm font-medium pt-2">
              <input
                type="checkbox"
                checked={publishOnCreate}
                onChange={(e) => setPublishOnCreate(e.target.checked)}
                className="h-4 w-4 rounded border-surface-border text-brand-500"
              />
              <span>Publish immediately after saving (subject to marketplace moderation)</span>
            </label>
          )}
        </CardContent>
      </Card>

      <div className="flex justify-end">
        <Button type="submit" size="lg" isLoading={isSubmitting}>
          {submitLabel}
        </Button>
      </div>
    </form>
  );
}
