"use client";

import * as React from "react";
import Link from "next/link";
import {
  Bike,
  Clock,
  ShieldCheck,
  IndianRupee,
  MapPin,
  ArrowRight,
  Phone,
  Mail,
  MessageCircle,
  BarChart3,
  CheckCircle2,
  Navigation,
  Sparkles,
  Wallet,
} from "lucide-react";
import { ReisenLogo } from "@/components/shared/ReisenLogo";
import {
  DEFAULT_SITE_CONFIG,
  PublicServiceCity,
  PublicSiteConfig,
  usePublicServiceCities,
  useSiteConfig,
} from "@/hooks/useSiteConfig";

const features = [
  {
    icon: Clock,
    title: "Fast Pickup",
    description:
      "Get matched with the nearest verified captain in seconds and zip past traffic congestion to reach on time.",
  },
  {
    icon: ShieldCheck,
    title: "Safe Rides",
    description:
      "Every captain undergoes strict KYC, driving licence verification, and live GPS tracking with SOS support.",
  },
  {
    icon: IndianRupee,
    title: "Transparent Pricing",
    description:
      "See your exact fare upfront before you book. No hidden fees, no surprise surge shocks.",
  },
];

const steps = [
  {
    number: "01",
    title: "Enter your destination",
    description:
      "Pin your pickup and drop-off points on the map and review your upfront fare estimate.",
  },
  {
    number: "02",
    title: "Match with a Captain",
    description:
      "A nearby verified Reisen captain accepts your ride and heads straight to your pickup spot.",
  },
  {
    number: "03",
    title: "Hop on & arrive fast",
    description:
      "Verify your ride PIN, put on the complimentary helmet, and glide through traffic safely.",
  },
];

export function LandingPageClient({
  initialSiteConfig,
  initialServiceCities,
}: {
  initialSiteConfig?: PublicSiteConfig | null;
  initialServiceCities?: PublicServiceCity[];
}) {
  const { data: siteConfig } = useSiteConfig(initialSiteConfig);
  const { data: serviceCities, isLoading: citiesLoading } =
    usePublicServiceCities(initialServiceCities);
  const cfg = siteConfig ?? initialSiteConfig ?? DEFAULT_SITE_CONFIG;
  const brandTitle =
    cfg.brand_name.toLowerCase() === "reisen"
      ? "Reisen"
      : cfg.brand_name;
  const telHref = `tel:${cfg.support_phone.replace(/[^+\d]/g, "")}`;
  const citiesList = serviceCities ?? initialServiceCities ?? [];
  const activeCities = citiesList.filter((c) => c.status === "Active");
  const activeCityCount = activeCities.length;
  const [heroMode, setHeroMode] = React.useState<"ride" | "captain">("ride");
  const [selectedCitySlug, setSelectedCitySlug] = React.useState<string>("");
  const selectedHeroCity =
    activeCities.find((c) => c.slug === selectedCitySlug) ?? activeCities[0] ?? null;

  return (
    <div className="flex min-h-screen flex-col bg-surface-primary">
      {/* Top Navbar */}
      <header className="sticky top-0 z-40 border-b border-surface-border/70 bg-white/90 backdrop-blur-md">
        <div className="page-container flex h-16 items-center justify-between">
          <Link href="/" className="flex items-center no-underline" aria-label="REISEN Home">
            <ReisenLogo brandName={cfg.brand_name} size="md" />
          </Link>

          <nav
            aria-label="Primary navigation"
            className="hidden items-center gap-7 text-sm font-medium text-text-secondary md:flex"
          >
            <a href="#features" className="hover:text-brand-600 transition-colors">
              Why Reisen
            </a>
            <a href="#how-it-works" className="hover:text-brand-600 transition-colors">
              How it Works
            </a>
            <Link href="/cars" className="font-semibold text-brand-600 hover:text-brand-700 transition-colors">
              Rent a Car
            </Link>
            <a href="#cities" className="hover:text-brand-600 transition-colors">
              Cities
            </a>
          </nav>

          <div className="flex items-center gap-2 sm:gap-3">
            <Link
              href="/cars"
              className="inline-flex items-center rounded-lg border border-brand-200 bg-brand-50 px-3 py-2 text-xs sm:text-sm font-semibold text-brand-700 transition-colors hover:bg-brand-100 md:hidden"
            >
              Rent a Car
            </Link>
            <Link
              href="/captain"
              className="hidden rounded-lg px-3.5 py-2 text-sm font-medium text-text-secondary transition-colors hover:bg-surface-tertiary hover:text-text-primary sm:inline-flex"
            >
              Captain Portal
            </Link>
            <Link
              href="/ride"
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-500 px-3.5 sm:px-4 py-2 text-xs sm:text-sm font-semibold text-white shadow-sm transition-colors hover:bg-brand-600"
            >
              Book a Ride
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>
        </div>
      </header>

      <main className="flex-1">
        {/* Hero Section */}
        <section className="relative overflow-hidden bg-gradient-to-br from-brand-500 via-brand-600 to-brand-800 py-20 text-white lg:py-28">
          <div className="pointer-events-none absolute -right-24 -top-24 h-96 w-96 rounded-full bg-white/10 blur-3xl" />
          <div className="pointer-events-none absolute -bottom-24 left-10 h-72 w-72 rounded-full bg-brand-300/20 blur-3xl" />

          <div className="page-container relative grid items-center gap-12 lg:grid-cols-2">
            <div className="space-y-6">
              <div className="inline-flex items-center gap-2 rounded-full bg-white/15 px-3.5 py-1.5 text-xs font-semibold uppercase tracking-wider text-white backdrop-blur-sm">
                <Navigation className="h-3.5 w-3.5" aria-hidden="true" />
                {cfg.hero_badge_text}
              </div>

              <h1 className="text-4xl font-extrabold leading-tight tracking-tight sm:text-5xl lg:text-6xl">
                {cfg.hero_title}{" "}
                <span className="text-brand-100">{brandTitle}.</span>
              </h1>

              <p className="max-w-xl text-base leading-relaxed text-brand-50 sm:text-lg">
                {cfg.hero_subtitle}
              </p>

              <div className="flex flex-wrap items-center gap-3 sm:gap-4 pt-2">
                <Link
                  href="/ride"
                  className="inline-flex items-center gap-2 rounded-xl bg-white px-5 sm:px-6 py-3.5 text-sm sm:text-base font-bold text-brand-600 shadow-lg transition-all hover:bg-brand-50"
                >
                  Book a Ride
                  <ArrowRight className="h-5 w-5" aria-hidden="true" />
                </Link>
                <Link
                  href="/cars"
                  className="inline-flex items-center gap-2 rounded-xl border-2 border-white bg-slate-950/35 px-5 sm:px-6 py-3.5 text-sm sm:text-base font-bold text-white shadow-lg backdrop-blur-sm transition-all hover:bg-slate-950/55"
                >
                  Rent a Car
                  <ArrowRight className="h-5 w-5" aria-hidden="true" />
                </Link>
                <Link
                  href="/captain"
                  className="inline-flex items-center gap-2 rounded-xl border border-white/50 bg-white/10 px-5 py-3.5 text-sm sm:text-base font-semibold text-white backdrop-blur-sm transition-all hover:bg-white/20"
                >
                  Become a Captain
                </Link>
                <Link
                  href="/provider/apply"
                  className="inline-flex items-center gap-2 rounded-xl border border-white/40 bg-white/5 px-5 py-3.5 text-sm sm:text-base font-semibold text-white/95 backdrop-blur-sm transition-all hover:bg-white/15"
                >
                  List Rental Cars
                </Link>
              </div>

              <div className="flex flex-wrap items-center gap-6 pt-4 text-sm text-brand-100">
                <span className="flex items-center gap-1.5">
                  <CheckCircle2 className="h-4 w-4 text-white" aria-hidden="true" />
                  100% Verified Captains
                </span>
                <span className="flex items-center gap-1.5">
                  <CheckCircle2 className="h-4 w-4 text-white" aria-hidden="true" />
                  Helmet Included
                </span>
                <span className="flex items-center gap-1.5">
                  <CheckCircle2 className="h-4 w-4 text-white" aria-hidden="true" />
                  Live GPS Tracking
                </span>
              </div>
            </div>

            {/* Hero Interactive Widget (Dynamic Cities & Zero Static Fake Metrics) */}
            <div className="flex justify-center lg:justify-end">
              <div className="w-full max-w-md rounded-3xl border border-white/25 bg-white/10 p-5 sm:p-7 backdrop-blur-md shadow-2xl">
                <div className="rounded-2xl bg-white p-6 text-text-primary shadow-card">
                  {/* Interactive Role Switcher */}
                  <div className="mb-5 grid grid-cols-2 rounded-xl bg-surface-secondary p-1 text-xs font-semibold">
                    <button
                      type="button"
                      onClick={() => setHeroMode("ride")}
                      className={
                        heroMode === "ride"
                          ? "flex items-center justify-center gap-1.5 rounded-lg bg-brand-500 py-2 text-white shadow-sm transition-all"
                          : "flex items-center justify-center gap-1.5 rounded-lg py-2 text-text-secondary hover:text-text-primary transition-all"
                      }
                    >
                      <Bike className="h-3.5 w-3.5" aria-hidden="true" />
                      Book a Ride
                    </button>
                    <button
                      type="button"
                      onClick={() => setHeroMode("captain")}
                      className={
                        heroMode === "captain"
                          ? "flex items-center justify-center gap-1.5 rounded-lg bg-slate-900 py-2 text-white shadow-sm transition-all"
                          : "flex items-center justify-center gap-1.5 rounded-lg py-2 text-text-secondary hover:text-text-primary transition-all"
                      }
                    >
                      <Wallet className="h-3.5 w-3.5" aria-hidden="true" />
                      Drive &amp; Earn
                    </button>
                  </div>

                  {heroMode === "ride" ? (
                    <div className="space-y-4">
                      <div className="flex items-center justify-between">
                        <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-1 text-[11px] font-semibold text-emerald-700">
                          <span className="h-2 w-2 rounded-full bg-emerald-500 animate-pulse" />
                          {selectedHeroCity
                            ? `Live in ${selectedHeroCity.name}`
                            : "Live Bike Dispatch"}
                        </span>
                        <Sparkles className="h-4 w-4 text-brand-500" aria-hidden="true" />
                      </div>

                      {activeCities.length > 0 && (
                        <div className="flex flex-wrap gap-1.5">
                          {activeCities.slice(0, 4).map((city) => {
                            const selected = selectedHeroCity?.id === city.id;
                            return (
                              <button
                                key={city.id}
                                type="button"
                                onClick={() => setSelectedCitySlug(city.slug)}
                                className={
                                  selected
                                    ? "rounded-lg border border-brand-500 bg-brand-50 px-2.5 py-1 text-xs font-semibold text-brand-700"
                                    : "rounded-lg border border-surface-border bg-surface-secondary px-2.5 py-1 text-xs font-medium text-text-secondary hover:border-brand-300"
                                }
                              >
                                {city.name}
                              </button>
                            );
                          })}
                        </div>
                      )}

                      {/* Route Preview Visual */}
                      <div className="rounded-xl border border-surface-border bg-surface-secondary/70 p-3.5">
                        <div className="flex items-start gap-3">
                          <div className="mt-1 flex flex-col items-center">
                            <span className="h-2.5 w-2.5 rounded-full bg-emerald-500 ring-4 ring-emerald-100" />
                            <span className="my-1 h-5 w-0.5 border-l-2 border-dashed border-slate-300" />
                            <span className="h-2.5 w-2.5 rounded-full bg-brand-500 ring-4 ring-brand-100" />
                          </div>
                          <div className="min-w-0 flex-1 space-y-2.5 text-left">
                            <div>
                              <p className="text-[11px] font-medium uppercase tracking-wide text-text-muted">
                                Pickup Point
                              </p>
                              <p className="truncate text-sm font-semibold text-text-primary">
                                {selectedHeroCity
                                  ? `${selectedHeroCity.name}, ${selectedHeroCity.state}`
                                  : "Your Current GPS Location"}
                              </p>
                            </div>
                            <div>
                              <p className="text-[11px] font-medium uppercase tracking-wide text-text-muted">
                                Drop-off Areas
                              </p>
                              {selectedHeroCity && selectedHeroCity.active_areas.length > 0 ? (
                                <p className="truncate text-xs font-medium text-brand-700">
                                  {selectedHeroCity.active_areas.slice(0, 3).join(" • ")}
                                </p>
                              ) : (
                                <p className="text-xs text-text-secondary">
                                  Enter destination to view exact fare
                                </p>
                              )}
                            </div>
                          </div>
                        </div>
                        {selectedHeroCity?.operating_hours_start &&
                          selectedHeroCity?.operating_hours_end && (
                            <p className="mt-2.5 flex items-center gap-1 border-t border-surface-border pt-2 text-[11px] text-text-muted">
                              <Clock className="h-3 w-3 text-brand-500" aria-hidden="true" />
                              Active Hours: {selectedHeroCity.operating_hours_start} –{" "}
                              {selectedHeroCity.operating_hours_end}
                            </p>
                          )}
                      </div>

                      <Link
                        href="/ride"
                        className="flex w-full items-center justify-center gap-2 rounded-xl bg-brand-500 px-4 py-3 text-sm font-bold text-white shadow-sm transition-colors hover:bg-brand-600"
                      >
                        Check Live Fare &amp; Book
                        <ArrowRight className="h-4 w-4" aria-hidden="true" />
                      </Link>

                      <div className="grid grid-cols-3 gap-2 border-t border-surface-border pt-3 text-center">
                        <div>
                          <p className="text-xs font-bold text-text-primary">Upfront</p>
                          <p className="text-[11px] text-text-muted">Exact Fare</p>
                        </div>
                        <div>
                          <p className="text-xs font-bold text-text-primary">KYC</p>
                          <p className="text-[11px] text-text-muted">Verified Fleet</p>
                        </div>
                        <div>
                          <p className="text-xs font-bold text-text-primary">SOS</p>
                          <p className="text-[11px] text-text-muted">Live Safety</p>
                        </div>
                      </div>
                    </div>
                  ) : (
                    <div className="space-y-4">
                      <div className="flex items-center justify-between">
                        <span className="inline-flex items-center gap-1.5 rounded-full bg-brand-50 px-2.5 py-1 text-[11px] font-semibold text-brand-700">
                          Captain Partner Portal
                        </span>
                        <Bike className="h-4 w-4 text-brand-500" aria-hidden="true" />
                      </div>
                      <h2 className="text-lg font-bold text-text-primary">
                        Ride on your schedule. Track every rupee clearly.
                      </h2>
                      <ul className="space-y-2.5 text-sm text-text-secondary">
                        <li className="flex items-center gap-2">
                          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" aria-hidden="true" />
                          Go online or offline anytime in active zones
                        </li>
                        <li className="flex items-center gap-2">
                          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" aria-hidden="true" />
                          Collect trip fares directly &amp; see instant trip ledger
                        </li>
                        <li className="flex items-center gap-2">
                          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" aria-hidden="true" />
                          Simple weekly UPI QR dispatch settlement
                        </li>
                      </ul>
                      <Link
                        href="/auth/captain"
                        className="flex w-full items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 py-3 text-sm font-bold text-white shadow-sm transition-colors hover:bg-slate-800"
                      >
                        Start Driving with {brandTitle}
                        <ArrowRight className="h-4 w-4" aria-hidden="true" />
                      </Link>
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Features Section */}
        <section id="features" className="py-20 bg-surface-primary">
          <div className="page-container">
            <div className="mx-auto max-w-2xl text-center">
              <span className="text-xs font-bold uppercase tracking-widest text-brand-600">
                Built for Indian Commuters
              </span>
              <h2 className="mt-2 text-3xl font-bold text-text-primary sm:text-4xl">
                Why ride with Reisen?
              </h2>
              <p className="mt-3 text-base text-text-secondary">
                Designed from the ground up for quick urban hops, last-mile metro
                connections, and daily office commutes.
              </p>
            </div>

            <div className="mt-14 grid gap-8 md:grid-cols-3">
              {features.map((feature) => {
                const Icon = feature.icon;
                return (
                  <div
                    key={feature.title}
                    className="rounded-2xl border border-surface-border bg-surface-primary p-7 shadow-card transition-all hover:-translate-y-1 hover:shadow-hover"
                  >
                    <div className="mb-5 flex h-12 w-12 items-center justify-center rounded-xl bg-brand-50 text-brand-500">
                      <Icon className="h-6 w-6" aria-hidden="true" />
                    </div>
                    <h3 className="text-xl font-semibold text-text-primary">
                      {feature.title}
                    </h3>
                    <p className="mt-2.5 text-sm leading-relaxed text-text-secondary">
                      {feature.description}
                    </p>
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        {/* How It Works Section */}
        <section id="how-it-works" className="bg-surface-secondary py-20 border-y border-surface-border">
          <div className="page-container">
            <div className="mx-auto max-w-2xl text-center">
              <span className="text-xs font-bold uppercase tracking-widest text-brand-600">
                Simple &amp; Seamless
              </span>
              <h2 className="mt-2 text-3xl font-bold text-text-primary sm:text-4xl">
                How Reisen works
              </h2>
              <p className="mt-3 text-base text-text-secondary">
                From doorstep to destination in three effortless steps.
              </p>
            </div>

            <div className="mt-14 grid gap-8 md:grid-cols-3">
              {steps.map((step) => (
                <div
                  key={step.number}
                  className="relative rounded-2xl border border-surface-border bg-surface-primary p-7 shadow-card"
                >
                  <div className="mb-5 flex h-12 w-12 items-center justify-center rounded-full bg-brand-500 text-base font-bold text-white shadow-sm">
                    {step.number}
                  </div>
                  <h3 className="text-lg font-semibold text-text-primary">
                    {step.title}
                  </h3>
                  <p className="mt-2 text-sm leading-relaxed text-text-secondary">
                    {step.description}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* City Availability Section */}
        <section id="cities" className="py-20 bg-surface-primary">
          <div className="page-container">
            <div className="rounded-3xl border border-surface-border bg-surface-secondary p-8 sm:p-12">
              <div className="flex flex-col justify-between gap-6 md:flex-row md:items-end">
                <div>
                  <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-widest text-brand-600">
                    <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
                    City Network
                  </span>
                  <h2 className="mt-2 text-2xl font-bold text-text-primary sm:text-3xl">
                    {activeCityCount > 0
                      ? `Currently serving ${activeCityCount} ${
                          activeCityCount === 1 ? "city" : "cities"
                        } in India. Expanding soon.`
                      : "Currently serving select cities in India. Expanding soon."}
                  </h2>
                  <p className="mt-2 max-w-xl text-sm text-text-secondary">
                    Operating in full compliance with state aggregator guidelines
                    and live verified service zones configured by operations.
                  </p>
                </div>
                <Link
                  href="/auth/captain"
                  className="inline-flex shrink-0 items-center gap-2 rounded-xl bg-slate-900 px-5 py-3 text-sm font-semibold text-white transition-colors hover:bg-slate-800"
                >
                  Drive in your city
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
              </div>

              {citiesLoading && citiesList.length === 0 ? (
                <div className="mt-8 grid gap-4 sm:grid-cols-2 md:grid-cols-3">
                  {[1, 2, 3].map((idx) => (
                    <div
                      key={idx}
                      className="h-24 animate-pulse rounded-xl border border-surface-border bg-surface-primary/70 p-5"
                    />
                  ))}
                </div>
              ) : citiesList.length === 0 ? (
                <div className="mt-8 rounded-xl border border-dashed border-surface-border bg-surface-primary px-6 py-8 text-center text-sm text-text-secondary">
                  Operational cities are being updated. Please check back shortly or apply as a Captain partner.
                </div>
              ) : (
                <div className="mt-8 grid gap-4 sm:grid-cols-2 md:grid-cols-3">
                  {citiesList.map((city) => (
                    <div
                      key={city.id}
                      className="flex flex-col justify-between gap-3 rounded-xl border border-surface-border bg-surface-primary px-5 py-4 shadow-sm"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex items-start gap-2.5">
                          <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-brand-500" aria-hidden="true" />
                          <div>
                            <p className="font-semibold leading-snug text-text-primary">
                              {city.name}
                            </p>
                            <p className="text-xs text-text-muted">{city.state}</p>
                          </div>
                        </div>
                        <span
                          className={
                            city.status === "Active"
                              ? "shrink-0 rounded-full bg-green-100 px-2.5 py-0.5 text-xs font-medium text-green-800"
                              : "shrink-0 rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-medium text-amber-800"
                          }
                        >
                          {city.status}
                        </span>
                      </div>

                      <div className="space-y-1.5 border-t border-surface-border/70 pt-2.5">
                        {city.active_areas.length > 0 ? (
                          <div className="flex flex-wrap items-center gap-1.5">
                            {city.active_areas.slice(0, 3).map((area) => (
                              <span
                                key={area}
                                className="rounded-md bg-brand-50 px-2 py-0.5 text-[11px] font-medium text-brand-700"
                              >
                                {area}
                              </span>
                            ))}
                            {city.active_areas.length > 3 && (
                              <span className="text-[11px] font-medium text-text-muted">
                                +{city.active_areas.length - 3} more areas
                              </span>
                            )}
                          </div>
                        ) : (
                          <p className="text-xs text-text-muted">
                            {city.status === "Active"
                              ? "Service zone check active at booking"
                              : "Service zones onboarding soon"}
                          </p>
                        )}

                        {city.operating_hours_start && city.operating_hours_end && (
                          <p className="flex items-center gap-1 text-[11px] text-text-muted">
                            <Clock className="h-3 w-3" aria-hidden="true" />
                            Hours: {city.operating_hours_start} – {city.operating_hours_end}
                          </p>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-surface-border bg-slate-950 py-12 text-slate-300">
        <div className="page-container">
          <div className="grid gap-10 md:grid-cols-4">
            <div className="space-y-3 md:col-span-2">
              <div className="flex items-center">
                <ReisenLogo brandName={cfg.brand_name} size="md" darkSurface />
              </div>
              <p className="max-w-sm text-sm text-slate-400">
                {cfg.footer_tagline}
              </p>
              <div className="flex flex-wrap gap-5 pt-2 text-sm text-slate-400">
                <a
                  href={telHref}
                  className="flex items-center gap-1.5 transition-colors hover:text-brand-300"
                >
                  <Phone className="h-4 w-4 text-brand-400" aria-hidden="true" />
                  {cfg.support_phone}
                </a>
                <a
                  href={`mailto:${cfg.support_email}`}
                  className="flex items-center gap-1.5 transition-colors hover:text-brand-300"
                >
                  <Mail className="h-4 w-4 text-brand-400" aria-hidden="true" />
                  {cfg.support_email}
                </a>
                {cfg.whatsapp_support_url && (
                  <a
                    href={cfg.whatsapp_support_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex items-center gap-1.5 transition-colors hover:text-brand-300"
                  >
                    <MessageCircle className="h-4 w-4 text-brand-400" aria-hidden="true" />
                    WhatsApp Support
                  </a>
                )}
              </div>
            </div>

            <div className="space-y-3">
              <h3 className="text-sm font-semibold text-white">Applications</h3>
              <ul className="space-y-2 text-sm">
                <li>
                  <Link href="/ride" className="hover:text-brand-400 transition-colors">
                    Passenger App
                  </Link>
                </li>
                <li>
                  <Link href="/cars" className="hover:text-brand-400 transition-colors">
                    Rent a Car
                  </Link>
                </li>
                <li>
                  <Link href="/captain" className="hover:text-brand-400 transition-colors">
                    Captain Portal
                  </Link>
                </li>
                <li>
                  <Link href="/provider/apply" className="hover:text-brand-400 transition-colors">
                    List Rental Cars
                  </Link>
                </li>
                <li>
                  <Link
                    href="/admin"
                    rel="nofollow"
                    className="hover:text-brand-400 transition-colors"
                  >
                    Admin Console
                  </Link>
                </li>
              </ul>
            </div>

            <div className="space-y-3">
              <h3 className="text-sm font-semibold text-white">Sign In</h3>
              <ul className="space-y-2 text-sm">
                <li>
                  <Link
                    href="/auth/passenger"
                    className="hover:text-brand-400 transition-colors"
                  >
                    Passenger Login
                  </Link>
                </li>
                <li>
                  <Link
                    href="/auth/captain"
                    className="hover:text-brand-400 transition-colors"
                  >
                    Captain Login
                  </Link>
                </li>
                <li>
                  <Link
                    href="/auth/provider"
                    rel="nofollow"
                    className="hover:text-brand-400 transition-colors"
                  >
                    Rental Partner Login
                  </Link>
                </li>
                <li>
                  <Link
                    href="/auth/admin"
                    rel="nofollow"
                    className="hover:text-brand-400 transition-colors"
                  >
                    Admin Sign In
                  </Link>
                </li>
                <li>
                  <Link
                    href="/analytics"
                    rel="nofollow"
                    className="inline-flex items-center gap-1.5 font-medium text-brand-400 hover:text-brand-300 transition-colors"
                  >
                    <BarChart3 className="h-3.5 w-3.5" aria-hidden="true" />
                    Site Analytics
                  </Link>
                </li>
              </ul>
            </div>
          </div>

          <div className="mt-10 flex flex-col items-center justify-between gap-4 border-t border-slate-800 pt-6 text-xs text-slate-500 sm:flex-row">
            <p>© {new Date().getFullYear()} {cfg.company_name} All rights reserved.</p>
            <div className="flex flex-wrap items-center justify-center gap-4">
              <Link href="/privacy" className="hover:text-brand-400 transition-colors">
                Privacy Policy
              </Link>
              <Link href="/terms" className="hover:text-brand-400 transition-colors">
                Terms
              </Link>
              <Link
                href="/analytics"
                rel="nofollow"
                className="inline-flex items-center gap-1 font-medium text-brand-400 hover:text-brand-300 transition-colors"
              >
                <BarChart3 className="h-3.5 w-3.5" aria-hidden="true" />
                Site Analytics
              </Link>
              <span>{cfg.footer_note}</span>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}
