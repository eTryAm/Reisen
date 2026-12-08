"use client";

import * as React from "react";
import Link from "next/link";
import {
  ArrowRight,
  Building2,
  Calendar,
  Car,
  CheckCircle2,
  Filter,
  MapPin,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  UserCheck,
  X,
} from "lucide-react";
import { ReisenLogo } from "@/components/shared/ReisenLogo";
import { Button } from "@/components/ui/Button";
import { Badge } from "@/components/ui/Badge";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { RentalCarCard } from "@/components/rental/RentalCarCard";
import {
  RENTAL_CATEGORY_OPTIONS,
  getDefaultRentalWindow,
} from "@/components/rental/rental-helpers";
import {
  usePublicRentalProviders,
  useRentalCities,
  useRentalSettings,
  useSearchRentalCars,
} from "@/hooks/useRentals";
import { useAuthStore } from "@/store/authStore";

function CarsMarketplaceContent() {
  const { isAuthenticated, user } = useAuthStore();
  const defaultWindow = React.useMemo(() => getDefaultRentalWindow(), []);

  const [cityId, setCityId] = React.useState("");
  const [startLocal, setStartLocal] = React.useState(defaultWindow.startLocal);
  const [endLocal, setEndLocal] = React.useState(defaultWindow.endLocal);
  const [useDateFilter, setUseDateFilter] = React.useState(false);
  const [category, setCategory] = React.useState("");
  const [minBudgetRs, setMinBudgetRs] = React.useState("");
  const [maxBudgetRs, setMaxBudgetRs] = React.useState("");
  const [minSeats, setMinSeats] = React.useState("");
  const [transmission, setTransmission] = React.useState("");
  const [fuelType, setFuelType] = React.useState("");
  const [hasAc, setHasAc] = React.useState(false);
  const [rentalMode, setRentalMode] = React.useState<"" | "self_drive" | "with_driver">("");
  const [driverAvailableOnly, setDriverAvailableOnly] = React.useState(false);
  const [providerId, setProviderId] = React.useState("");
  const [availableOnly, setAvailableOnly] = React.useState(true);
  const [q, setQ] = React.useState("");
  const [sortBy, setSortBy] = React.useState<
    "recommended" | "price_asc" | "price_desc" | "seats_desc"
  >("recommended");
  const [page, setPage] = React.useState(1);
  const [mobileFiltersOpen, setMobileFiltersOpen] = React.useState(false);

  const { data: settings } = useRentalSettings();
  const { data: cities = [] } = useRentalCities();
  const { data: providers = [] } = usePublicRentalProviders(cityId || undefined);

  const startIso = React.useMemo(() => {
    if (!useDateFilter || !startLocal) return undefined;
    const d = new Date(startLocal);
    return Number.isNaN(d.getTime()) ? undefined : d.toISOString();
  }, [useDateFilter, startLocal]);

  const endIso = React.useMemo(() => {
    if (!useDateFilter || !endLocal) return undefined;
    const d = new Date(endLocal);
    return Number.isNaN(d.getTime()) ? undefined : d.toISOString();
  }, [useDateFilter, endLocal]);

  const searchQuery = useSearchRentalCars({
    city_id: cityId || undefined,
    start_at: startIso,
    end_at: endIso,
    category: category || undefined,
    min_budget_paise: minBudgetRs ? Math.round(Number(minBudgetRs) * 100) : undefined,
    max_budget_paise: maxBudgetRs ? Math.round(Number(maxBudgetRs) * 100) : undefined,
    min_seats: minSeats ? Number(minSeats) : undefined,
    transmission: transmission || undefined,
    fuel_type: fuelType || undefined,
    has_ac: hasAc ? true : undefined,
    rental_mode: rentalMode,
    driver_available: driverAvailableOnly ? true : undefined,
    provider_id: providerId || undefined,
    available_only: availableOnly,
    q: q.trim() || undefined,
    sort_by: sortBy,
    page,
    page_size: 12,
  });

  const cars = searchQuery.data?.items ?? [];
  const totalCars = searchQuery.data?.total ?? 0;
  const totalPages = searchQuery.data?.total_pages ?? 1;

  const detailSearchParams = React.useMemo(() => {
    if (!useDateFilter) return "";
    const sp = new URLSearchParams();
    if (startLocal) sp.set("start", startLocal);
    if (endLocal) sp.set("end", endLocal);
    return sp.toString();
  }, [useDateFilter, startLocal, endLocal]);

  const resetFilters = () => {
    setCityId("");
    setUseDateFilter(false);
    setCategory("");
    setMinBudgetRs("");
    setMaxBudgetRs("");
    setMinSeats("");
    setTransmission("");
    setFuelType("");
    setHasAc(false);
    setRentalMode("");
    setDriverAvailableOnly(false);
    setProviderId("");
    setAvailableOnly(true);
    setQ("");
    setSortBy("recommended");
    setPage(1);
  };

  const renderFiltersBody = () => (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <h3 className="flex items-center gap-2 text-sm font-bold text-text-primary">
          <Filter className="h-4 w-4 text-brand-500" />
          Filter Cars
        </h3>
        <button
          type="button"
          onClick={resetFilters}
          className="text-xs font-medium text-brand-600 hover:underline"
        >
          Reset all
        </button>
      </div>

      {/* Category */}
      <div className="space-y-1.5">
        <label className="text-xs font-semibold text-text-secondary">Category</label>
        <select
          value={category}
          onChange={(e) => {
            setCategory(e.target.value);
            setPage(1);
          }}
          className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
        >
          <option value="">All Car Categories</option>
          {RENTAL_CATEGORY_OPTIONS.map((c) => (
            <option key={c.value} value={c.value}>
              {c.label}
            </option>
          ))}
        </select>
      </div>

      {/* Mode */}
      <div className="space-y-1.5">
        <label className="text-xs font-semibold text-text-secondary">Rental Mode</label>
        <select
          value={rentalMode}
          onChange={(e) => {
            setRentalMode(e.target.value as "" | "self_drive" | "with_driver");
            setPage(1);
          }}
          className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
        >
          <option value="">Any Mode (Self-Drive or Chauffeur)</option>
          <option value="self_drive">Self-Drive</option>
          <option value="with_driver">With Driver</option>
        </select>
      </div>

      {/* Budget per Day */}
      <div className="space-y-1.5">
        <label className="text-xs font-semibold text-text-secondary">Daily Budget (INR / day)</label>
        <div className="grid grid-cols-2 gap-2">
          <Input
            type="number"
            min={0}
            placeholder="Min ₹"
            value={minBudgetRs}
            onChange={(e) => {
              setMinBudgetRs(e.target.value);
              setPage(1);
            }}
          />
          <Input
            type="number"
            min={0}
            placeholder="Max ₹"
            value={maxBudgetRs}
            onChange={(e) => {
              setMaxBudgetRs(e.target.value);
              setPage(1);
            }}
          />
        </div>
      </div>

      {/* Seats */}
      <div className="space-y-1.5">
        <label className="text-xs font-semibold text-text-secondary">Minimum Seats</label>
        <select
          value={minSeats}
          onChange={(e) => {
            setMinSeats(e.target.value);
            setPage(1);
          }}
          className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
        >
          <option value="">Any Seating</option>
          <option value="4">4+ Seats</option>
          <option value="5">5+ Seats</option>
          <option value="6">6+ Seats</option>
          <option value="7">7+ Seats (SUV / MPV)</option>
        </select>
      </div>

      {/* Transmission */}
      <div className="space-y-1.5">
        <label className="text-xs font-semibold text-text-secondary">Transmission</label>
        <select
          value={transmission}
          onChange={(e) => {
            setTransmission(e.target.value);
            setPage(1);
          }}
          className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
        >
          <option value="">Any Transmission</option>
          <option value="manual">Manual</option>
          <option value="automatic">Automatic</option>
        </select>
      </div>

      {/* Fuel Type */}
      <div className="space-y-1.5">
        <label className="text-xs font-semibold text-text-secondary">Fuel Type</label>
        <select
          value={fuelType}
          onChange={(e) => {
            setFuelType(e.target.value);
            setPage(1);
          }}
          className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
        >
          <option value="">Any Fuel</option>
          <option value="petrol">Petrol</option>
          <option value="diesel">Diesel</option>
          <option value="cng">CNG</option>
          <option value="electric">Electric</option>
          <option value="hybrid">Hybrid</option>
        </select>
      </div>

      {/* Provider */}
      {providers.length > 0 && (
        <div className="space-y-1.5">
          <label className="text-xs font-semibold text-text-secondary">Rental Partner</label>
          <select
            value={providerId}
            onChange={(e) => {
              setProviderId(e.target.value);
              setPage(1);
            }}
            className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
          >
            <option value="">All Verified Partners</option>
            {providers.map((p) => (
              <option key={p.id} value={p.id}>
                {p.business_name}
              </option>
            ))}
          </select>
        </div>
      )}

      {/* Toggles */}
      <div className="space-y-2.5 border-t border-surface-border pt-3 text-sm">
        <label className="flex cursor-pointer items-center gap-2.5">
          <input
            type="checkbox"
            checked={hasAc}
            onChange={(e) => {
              setHasAc(e.target.checked);
              setPage(1);
            }}
            className="h-4 w-4 rounded border-surface-border text-brand-500"
          />
          <span className="text-text-primary">Air Conditioning (AC)</span>
        </label>

        <label className="flex cursor-pointer items-center gap-2.5">
          <input
            type="checkbox"
            checked={driverAvailableOnly}
            onChange={(e) => {
              setDriverAvailableOnly(e.target.checked);
              setPage(1);
            }}
            className="h-4 w-4 rounded border-surface-border text-brand-500"
          />
          <span className="text-text-primary">Driver Add-On Available</span>
        </label>

        <label className="flex cursor-pointer items-center gap-2.5">
          <input
            type="checkbox"
            checked={availableOnly}
            onChange={(e) => {
              setAvailableOnly(e.target.checked);
              setPage(1);
            }}
            className="h-4 w-4 rounded border-surface-border text-brand-500"
          />
          <span className="text-text-primary">Only Available Now</span>
        </label>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex flex-col bg-surface-secondary">
      {/* Header */}
      <header className="sticky top-0 z-40 border-b border-surface-border bg-surface-primary/95 backdrop-blur">
        <div className="page-container flex h-16 items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Link href="/" className="shrink-0">
              <ReisenLogo size="sm" badge="Rent a Car" />
            </Link>
          </div>

          <nav className="hidden items-center gap-5 text-sm font-medium text-text-secondary md:flex">
            <Link href="/ride" className="hover:text-brand-600 transition-colors">
              Bike & E-Rickshaw
            </Link>
            <Link href="/cars" className="font-semibold text-brand-600">
              Browse Cars
            </Link>
            <Link href="/provider/apply" className="hover:text-brand-600 transition-colors">
              List Your Fleet
            </Link>
            <Link href="/auth/provider" className="hover:text-brand-600 transition-colors">
              Partner Portal
            </Link>
          </nav>

          <div className="flex items-center gap-2">
            {isAuthenticated && user?.user_type === "passenger" ? (
              <Link
                href="/rentals"
                className="inline-flex items-center gap-1.5 rounded-lg bg-brand-500 px-3.5 py-2 text-xs sm:text-sm font-semibold text-white hover:bg-brand-600"
              >
                My Rentals
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            ) : isAuthenticated && user?.user_type === "car_provider" ? (
              <Link
                href="/provider"
                className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs sm:text-sm font-semibold text-white hover:bg-slate-800"
              >
                Provider Dashboard
              </Link>
            ) : (
              <Link
                href="/auth/passenger?next=/cars"
                className="inline-flex items-center gap-1.5 rounded-lg bg-brand-500 px-3.5 py-2 text-xs sm:text-sm font-semibold text-white hover:bg-brand-600"
              >
                Sign In to Book
              </Link>
            )}
          </div>
        </div>
      </header>

      {/* Hero Search Banner */}
      <section className="bg-gradient-to-br from-slate-900 via-slate-900 to-brand-950 text-white py-10 sm:py-12">
        <div className="page-container space-y-6">
          <div className="max-w-3xl space-y-2.5">
            <div className="inline-flex items-center gap-2 rounded-full bg-brand-500/20 px-3 py-1 text-xs font-semibold text-brand-300 ring-1 ring-brand-500/40">
              <Car className="h-3.5 w-3.5" />
              REISEN RENT A CAR MARKETPLACE
            </div>
            <h1 className="text-2xl font-extrabold tracking-tight sm:text-4xl">
              Rent Verified Cars Directly from Local Service Providers
            </h1>
            <p className="text-sm sm:text-base text-slate-300">
              Choose hourly, daily, or weekly rentals across self-drive and chauffeur options with
              transparent server-calculated pricing and clear refundable security deposits.
            </p>
          </div>

          {/* Unified Search Card */}
          <div className="rounded-2xl bg-white p-4 sm:p-5 text-text-primary shadow-xl">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-12 md:items-end">
              <div className="md:col-span-3 space-y-1">
                <label className="flex items-center gap-1 text-xs font-semibold text-text-secondary">
                  <MapPin className="h-3.5 w-3.5 text-brand-500" />
                  City
                </label>
                <select
                  value={cityId}
                  onChange={(e) => {
                    setCityId(e.target.value);
                    setProviderId("");
                    setPage(1);
                  }}
                  className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
                >
                  <option value="">All Operational Cities</option>
                  {cities.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}, {c.state} ({c.published_vehicles_count})
                    </option>
                  ))}
                </select>
              </div>

              <div className="md:col-span-4 space-y-1">
                <label className="flex items-center gap-1 text-xs font-semibold text-text-secondary">
                  <Search className="h-3.5 w-3.5 text-brand-500" />
                  Search Car, Model, Area or Agency
                </label>
                <input
                  type="text"
                  value={q}
                  onChange={(e) => {
                    setQ(e.target.value);
                    setPage(1);
                  }}
                  placeholder="e.g. Creta, Swift, Innova, Airport..."
                  className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm placeholder:text-text-muted focus-ring"
                />
              </div>

              <div className="md:col-span-3 space-y-1">
                <label className="flex items-center justify-between text-xs font-semibold text-text-secondary">
                  <span className="flex items-center gap-1">
                    <Calendar className="h-3.5 w-3.5 text-brand-500" />
                    Trip Dates
                  </span>
                  <button
                    type="button"
                    onClick={() => setUseDateFilter((v) => !v)}
                    className="text-[11px] font-semibold text-brand-600 hover:underline"
                  >
                    {useDateFilter ? "Clear Dates" : "Filter by Dates"}
                  </button>
                </label>
                <div className="text-xs text-text-secondary">
                  {useDateFilter ? (
                    <div className="grid grid-cols-2 gap-1.5">
                      <input
                        type="datetime-local"
                        value={startLocal}
                        onChange={(e) => {
                          setStartLocal(e.target.value);
                          setPage(1);
                        }}
                        className="h-10 w-full rounded-lg border border-surface-border px-2 text-xs"
                      />
                      <input
                        type="datetime-local"
                        value={endLocal}
                        onChange={(e) => {
                          setEndLocal(e.target.value);
                          setPage(1);
                        }}
                        className="h-10 w-full rounded-lg border border-surface-border px-2 text-xs"
                      />
                    </div>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setUseDateFilter(true)}
                      className="h-10 w-full rounded-lg border border-dashed border-surface-border px-3 text-left text-xs text-text-muted hover:border-brand-400 hover:text-text-primary"
                    >
                      Check real-time availability for dates...
                    </button>
                  )}
                </div>
              </div>

              <div className="md:col-span-2 space-y-1">
                <label className="block text-xs font-semibold text-text-secondary">Sort</label>
                <select
                  value={sortBy}
                  onChange={(e) =>
                    setSortBy(
                      e.target.value as "recommended" | "price_asc" | "price_desc" | "seats_desc"
                    )
                  }
                  className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm"
                >
                  <option value="recommended">Recommended</option>
                  <option value="price_asc">Price: Low to High</option>
                  <option value="price_desc">Price: High to Low</option>
                  <option value="seats_desc">Most Seats</option>
                </select>
              </div>
            </div>

            {/* Category Quick Chips */}
            <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-surface-border pt-3">
              <button
                type="button"
                onClick={() => {
                  setCategory("");
                  setPage(1);
                }}
                className={`rounded-full px-3 py-1 text-xs font-semibold transition-colors ${
                  category === ""
                    ? "bg-brand-500 text-white"
                    : "bg-surface-secondary text-text-secondary hover:bg-surface-tertiary"
                }`}
              >
                All Cars
              </button>
              {RENTAL_CATEGORY_OPTIONS.map((c) => (
                <button
                  key={c.value}
                  type="button"
                  onClick={() => {
                    setCategory(category === c.value ? "" : c.value);
                    setPage(1);
                  }}
                  className={`rounded-full px-3 py-1 text-xs font-semibold transition-colors ${
                    category === c.value
                      ? "bg-brand-500 text-white"
                      : "bg-surface-secondary text-text-secondary hover:bg-surface-tertiary"
                  }`}
                >
                  {c.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* Main Catalog Layout */}
      <main className="page-container flex-1 py-8 space-y-10">
        {settings && !settings.is_marketplace_enabled && (
          <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
            Reisen Rent a Car bookings are temporarily paused by marketplace administrators. Existing
            confirmed bookings can still be tracked from My Rentals.
          </div>
        )}

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Desktop Sidebar Filters */}
          <aside className="hidden lg:col-span-3 lg:block">
            <div className="sticky top-20 rounded-2xl border border-surface-border bg-surface-primary p-5 shadow-card">
              {renderFiltersBody()}
            </div>
          </aside>

          {/* Vehicle Results Grid */}
          <div className="lg:col-span-9 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-sm font-medium text-text-secondary">
                Showing <strong className="text-text-primary">{totalCars}</strong>{" "}
                {totalCars === 1 ? "car" : "cars"} from verified partners
              </p>

              <Button
                variant="outline"
                size="sm"
                className="lg:hidden"
                onClick={() => setMobileFiltersOpen(true)}
                leftIcon={<SlidersHorizontal className="h-4 w-4" />}
              >
                Filters
              </Button>
            </div>

            {searchQuery.isLoading ? (
              <div className="flex min-h-[260px] items-center justify-center rounded-2xl border border-surface-border bg-surface-primary">
                <LoadingSpinner size="lg" />
              </div>
            ) : cars.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-surface-border bg-surface-primary p-8 sm:p-12 text-center space-y-3">
                <Car className="mx-auto h-12 w-12 text-text-muted opacity-50" />
                <h2 className="text-lg font-bold text-text-primary">
                  No cars match your current search
                </h2>
                <p className="mx-auto max-w-md text-sm text-text-secondary">
                  Try clearing filters, choosing another city or date window, or partner with Reisen
                  if you operate a car rental fleet here.
                </p>
                <div className="flex flex-wrap justify-center gap-3 pt-2">
                  <Button variant="outline" onClick={resetFilters}>
                    Clear Filters
                  </Button>
                  <Link
                    href="/provider/apply"
                    className="inline-flex h-10 items-center rounded-lg bg-brand-500 px-4 text-sm font-semibold text-white hover:bg-brand-600"
                  >
                    List Your Rental Cars
                  </Link>
                </div>
              </div>
            ) : (
              <>
                <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-3">
                  {cars.map((car) => (
                    <RentalCarCard
                      key={car.id}
                      vehicle={car}
                      searchQueryString={detailSearchParams || undefined}
                    />
                  ))}
                </div>

                {totalPages > 1 && (
                  <div className="flex items-center justify-center gap-3 pt-4">
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={page <= 1}
                      onClick={() => setPage((p) => Math.max(1, p - 1))}
                    >
                      Previous
                    </Button>
                    <span className="text-sm text-text-secondary">
                      Page {page} of {totalPages}
                    </span>
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={page >= totalPages}
                      onClick={() => setPage((p) => p + 1)}
                    >
                      Next
                    </Button>
                  </div>
                )}
              </>
            )}
          </div>
        </div>

        {/* How Rent a Car Works & Partner Trust Block */}
        <section className="grid grid-cols-1 gap-6 rounded-2xl border border-surface-border bg-surface-primary p-6 sm:p-8 lg:grid-cols-3">
          <div className="space-y-2">
            <Badge variant="brand">Step 1 · Search & Compare</Badge>
            <h3 className="text-base font-bold text-text-primary">
              Browse Real Cars & Transparent Rates
            </h3>
            <p className="text-sm text-text-secondary">
              Filter by city, budget, transmission, seating, self-drive or optional driver add-on
              with real provider photos and clear refundable deposits.
            </p>
          </div>
          <div className="space-y-2">
            <Badge variant="info">Step 2 · Instant Overlap-Safe Quote</Badge>
            <h3 className="text-base font-bold text-text-primary">
              Select Self-Drive or With Driver
            </h3>
            <p className="text-sm text-text-secondary">
              Get an exact server-verified breakdown for your dates, toggle chauffeur assistance if
              offered, and submit your booking request.
            </p>
          </div>
          <div className="space-y-2">
            <Badge variant="success">Step 3 · Partner Handover & Support</Badge>
            <h3 className="text-base font-bold text-text-primary">
              Pick Up & Track in My Rentals
            </h3>
            <p className="text-sm text-text-secondary">
              Coordinate pickup directly with your KYC-verified partner while Reisen preserves your
              booking price snapshot and dispute protection.
            </p>
          </div>
        </section>

        {/* Partner Onboarding CTA */}
        <section className="flex flex-col items-start justify-between gap-4 rounded-2xl bg-slate-900 p-6 sm:p-8 text-white md:flex-row md:items-center">
          <div className="space-y-2 max-w-2xl">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-brand-400">
              <Building2 className="h-4 w-4" />
              Own a Car Rental Agency or Fleet?
            </div>
            <h2 className="text-xl font-bold sm:text-2xl">
              Partner with Reisen Rent a Car — Manage Your Own Fleet, Pricing & Driver Add-Ons
            </h2>
            <p className="text-sm text-slate-300">
              Apply online with your business verification details. Once reviewed by Reisen Admin,
              receive a private activation link to set up your fleet and start receiving bookings.
            </p>
          </div>
          <div className="flex flex-wrap gap-3 shrink-0">
            <Link
              href="/provider/apply"
              className="inline-flex h-11 items-center gap-2 rounded-xl bg-brand-500 px-5 text-sm font-semibold text-white hover:bg-brand-600"
            >
              Become a Partner
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/auth/provider"
              className="inline-flex h-11 items-center rounded-xl border border-slate-700 px-5 text-sm font-semibold text-slate-200 hover:bg-slate-800"
            >
              Partner Login
            </Link>
          </div>
        </section>

        {/* Trust strip */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 text-xs text-text-secondary">
          <div className="flex items-center gap-2.5 rounded-xl border border-surface-border bg-surface-primary p-4">
            <ShieldCheck className="h-5 w-5 shrink-0 text-emerald-600" />
            <span>KYC-verified rental agencies with auditable booking price snapshots</span>
          </div>
          <div className="flex items-center gap-2.5 rounded-xl border border-surface-border bg-surface-primary p-4">
            <CheckCircle2 className="h-5 w-5 shrink-0 text-brand-500" />
            <span>Real-time double-booking prevention across confirmed reservations</span>
          </div>
          <div className="flex items-center gap-2.5 rounded-xl border border-surface-border bg-surface-primary p-4">
            <UserCheck className="h-5 w-5 shrink-0 text-blue-600" />
            <span>Flexible self-drive or optional partner driver per vehicle</span>
          </div>
        </div>
      </main>

      {/* Mobile Filters Drawer */}
      {mobileFiltersOpen && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/50 lg:hidden">
          <div className="h-full w-full max-w-sm overflow-y-auto bg-surface-primary p-5 shadow-xl">
            <div className="mb-4 flex items-center justify-between border-b border-surface-border pb-3">
              <span className="font-bold text-text-primary">Filter Rental Cars</span>
              <button
                type="button"
                onClick={() => setMobileFiltersOpen(false)}
                className="rounded-lg p-1.5 text-text-muted hover:bg-surface-secondary"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            {renderFiltersBody()}
            <div className="mt-6 pt-4 border-t border-surface-border">
              <Button className="w-full" onClick={() => setMobileFiltersOpen(false)}>
                Show {totalCars} Cars
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default function CarsBrowsePage() {
  return (
    <React.Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-surface-secondary">
          <LoadingSpinner size="lg" />
        </div>
      }
    >
      <CarsMarketplaceContent />
    </React.Suspense>
  );
}
