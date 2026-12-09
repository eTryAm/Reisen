"use client";

import * as React from "react";
import { Building2, CalendarCheck2, Car, Gavel, IndianRupee, MapPin } from "lucide-react";
import { Card, CardContent } from "@/components/ui/Card";
import { AdminRentalsApplicationsTab } from "@/components/rental/AdminRentalsApplicationsTab";
import { AdminRentalsCitiesTab } from "@/components/rental/AdminRentalsCitiesTab";
import {
  AdminRentalsBookingsTab,
  AdminRentalsSettingsTab,
  AdminRentalsVehiclesTab,
} from "@/components/rental/AdminRentalsModerationTab";
import { useAdminRentalAnalytics } from "@/hooks/useRentals";
import { formatINR } from "@/lib/utils";

type TabId = "partners" | "vehicles" | "bookings" | "cities" | "settings";

export default function AdminRentalsPage() {
  const [tab, setTab] = React.useState<TabId>("partners");
  const { data: analytics } = useAdminRentalAnalytics();

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-text-primary flex items-center gap-2">
          <Car className="h-6 w-6 text-brand-500" />
          Rent a Car Marketplace Governance
        </h1>
        <p className="text-sm text-text-secondary">
          Verify partner agencies, review KYC documents, issue single-use portal invites, moderate
          listings & images, and resolve booking disputes.
        </p>
      </div>

      {/* Real Marketplace Analytics KPIs */}
      {analytics && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
          <Card>
            <CardContent className="p-4 flex items-center justify-between">
              <div>
                <p className="text-xs text-text-muted">Applications Pending</p>
                <p className="text-2xl font-extrabold text-amber-600">
                  {(analytics.applications.pending || 0) +
                    (analytics.applications.under_review || 0)}
                </p>
                <p className="text-[11px] text-text-secondary">
                  {analytics.applications.total || 0} total submitted
                </p>
              </div>
              <Building2 className="h-6 w-6 text-amber-500" />
            </CardContent>
          </Card>

          <Card>
            <CardContent className="p-4 flex items-center justify-between">
              <div>
                <p className="text-xs text-text-muted">Active Partners</p>
                <p className="text-2xl font-extrabold text-emerald-700">
                  {analytics.providers.approved || 0}
                </p>
                <p className="text-[11px] text-text-secondary">
                  {analytics.providers.requires_reverification || 0} need re-verify
                </p>
              </div>
              <Building2 className="h-6 w-6 text-emerald-600" />
            </CardContent>
          </Card>

          <Card>
            <CardContent className="p-4 flex items-center justify-between">
              <div>
                <p className="text-xs text-text-muted">Live Rental Cars</p>
                <p className="text-2xl font-extrabold text-text-primary">
                  {analytics.vehicles.published || 0}
                </p>
                <p className="text-[11px] text-text-secondary">
                  {analytics.vehicles.total || 0} total fleet
                </p>
              </div>
              <Car className="h-6 w-6 text-brand-500" />
            </CardContent>
          </Card>

          <Card>
            <CardContent className="p-4 flex items-center justify-between">
              <div>
                <p className="text-xs text-text-muted">Bookings / Open Disputes</p>
                <p className="text-2xl font-extrabold text-text-primary">
                  {analytics.bookings.total || 0}{" "}
                  <span className="text-sm font-bold text-red-600">
                    / {analytics.open_disputes}
                  </span>
                </p>
                <p className="text-[11px] text-text-secondary">
                  {analytics.bookings.confirmed_or_active || 0} active
                </p>
              </div>
              <Gavel className="h-6 w-6 text-blue-600" />
            </CardContent>
          </Card>

          <Card>
            <CardContent className="p-4 flex items-center justify-between">
              <div>
                <p className="text-xs text-text-muted">Verified Commission</p>
                <p className="text-2xl font-extrabold text-text-primary">
                  {formatINR(analytics.financial.platform_commission_paise || 0)}
                </p>
                <p className="text-[11px] text-text-secondary">
                  Volume: {formatINR(analytics.financial.gross_rental_volume_paise || 0)}
                </p>
              </div>
              <IndianRupee className="h-6 w-6 text-emerald-600" />
            </CardContent>
          </Card>
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-surface-border pb-3">
        {[
          { id: "partners", label: "Applications & Partners", icon: Building2 },
          { id: "vehicles", label: "Fleet & Photo Moderation", icon: Car },
          { id: "bookings", label: "Bookings & Disputes", icon: CalendarCheck2 },
          { id: "cities", label: "Operational Cities", icon: MapPin },
          { id: "settings", label: "Marketplace Policies", icon: Gavel },
        ].map((item) => {
          const Icon = item.icon;
          const active = tab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id as TabId)}
              className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-semibold transition-colors ${
                active
                  ? "bg-brand-500 text-white"
                  : "bg-surface-primary text-text-secondary hover:text-text-primary"
              }`}
            >
              <Icon className="h-4 w-4" />
              {item.label}
            </button>
          );
        })}
      </div>

      {tab === "partners" && <AdminRentalsApplicationsTab />}
      {tab === "vehicles" && <AdminRentalsVehiclesTab />}
      {tab === "bookings" && <AdminRentalsBookingsTab />}
      {tab === "cities" && <AdminRentalsCitiesTab />}
      {tab === "settings" && <AdminRentalsSettingsTab />}
    </div>
  );
}
