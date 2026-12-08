/** Shared TypeScript interfaces for Reisen Rent a Car Multi-Provider Marketplace. */

export type RentalVehicleCategory =
  | "hatchback"
  | "sedan"
  | "compact_suv"
  | "suv"
  | "mpv"
  | "luxury"
  | "ev";

export type RentalDriverChargeType = "per_day" | "per_booking" | "per_hour";

export type RentalBookingStatus =
  | "booking_requested"
  | "pending_provider_confirmation"
  | "confirmed"
  | "payment_pending"
  | "payment_confirmed"
  | "ready_for_pickup"
  | "rental_active"
  | "completed"
  | "cancellation_requested"
  | "cancelled"
  | "rejected"
  | "disputed";

export interface RentalExtraChargeItem {
  label: string;
  amount_paise: number;
  charge_type: "per_booking" | "per_day";
}

export interface RentalSeasonalRule {
  label: string;
  start_date: string;
  end_date: string;
  daily_rate_paise?: number | null;
  multiplier?: number | null;
}

export interface RentalVehiclePricing {
  id: string;
  vehicle_id: string;
  hourly_rate_paise?: number | null;
  daily_rate_paise: number;
  weekly_rate_paise?: number | null;
  weekend_rate_paise?: number | null;
  weekend_days: number[];
  seasonal_rules: RentalSeasonalRule[];
  peak_date_rules: RentalSeasonalRule[];
  included_km_per_day?: number | null;
  included_km_per_hour?: number | null;
  extra_km_charge_paise: number;
  security_deposit_paise: number;
  tax_percent: number;
  extra_charges: RentalExtraChargeItem[];
  pricing_version: number;
  updated_at: string;
}

export interface RentalVehicleImage {
  id: string;
  vehicle_id: string;
  image_category: string;
  file_name: string;
  mime_type: string;
  file_size_bytes: number;
  width?: number | null;
  height?: number | null;
  sort_order: number;
  is_cover: boolean;
  is_hidden_by_admin: boolean;
  moderation_note?: string | null;
  url: string;
  thumb_url: string;
  created_at: string;
}

export interface RentalPublicProviderSummary {
  id: string;
  business_name: string;
  slug: string;
  business_type: string;
  primary_city_name?: string | null;
  is_verified: boolean;
  operating_hours?: Record<string, unknown> | null;
  pickup_drop_policy?: string | null;
  cancellation_policy?: string | null;
  logo_url?: string | null;
}

export interface RentalVehicle {
  id: string;
  provider_id: string;
  city_id: string;
  city_name?: string | null;
  title: string;
  manufacturer: string;
  model: string;
  variant?: string | null;
  model_year?: number | null;
  vehicle_category: RentalVehicleCategory;
  color?: string | null;
  registration_masked?: string | null;
  registration_number?: string | null;
  seating_capacity: number;
  luggage_capacity?: string | null;
  transmission: "manual" | "automatic";
  fuel_type: "petrol" | "diesel" | "cng" | "electric" | "hybrid";
  has_ac: boolean;
  mileage_info?: string | null;
  description?: string | null;

  supports_self_drive: boolean;
  supports_with_driver: boolean;
  driver_available: boolean;
  driver_charge_paise: number;
  driver_charge_type: RentalDriverChargeType;
  driver_availability_hours?: string | null;
  driver_terms?: string | null;

  pickup_location_address: string;
  pickup_latitude?: number | null;
  pickup_longitude?: number | null;
  pickup_drop_instructions?: string | null;
  cancellation_policy?: string | null;
  rental_terms?: string | null;

  status: "draft" | "published" | "paused" | "suspended";
  moderation_status: "pending" | "approved" | "rejected" | "flagged";
  moderation_note?: string | null;
  is_available_toggle: boolean;
  is_currently_available: boolean;
  availability_note?: string | null;

  cover_image_url?: string | null;
  cover_thumb_url?: string | null;
  images: RentalVehicleImage[];
  pricing?: RentalVehiclePricing | null;
  provider?: RentalPublicProviderSummary | null;
  created_at: string;
  updated_at: string;
}

export interface PaginatedRentalVehicles {
  items: RentalVehicle[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface RentalCityOption {
  id: string;
  name: string;
  state: string;
  slug: string;
  center_latitude?: number | null;
  center_longitude?: number | null;
  published_vehicles_count: number;
}

export interface RentalQuoteBreakdown {
  vehicle_id: string;
  start_at: string;
  end_at: string;
  duration_hours: number;
  billable_days: number;
  pricing_unit_applied: string;
  rental_mode: "self_drive" | "with_driver";
  with_driver: boolean;
  is_available: boolean;
  availability_reason?: string | null;

  base_rental_paise: number;
  weekend_peak_adjustment_paise: number;
  driver_charge_paise: number;
  extra_charges_paise: number;
  extra_charges_items: Array<{
    label: string;
    charge_type: string;
    unit_amount_paise: number;
    total_paise: number;
  }>;
  tax_paise: number;
  platform_fee_paise: number;
  discount_paise: number;
  total_rental_paise: number;
  security_deposit_paise: number;
  total_payable_paise: number;
  platform_commission_paise: number;
  provider_net_paise: number;
  pricing_version: number;
}

export interface RentalPaymentRecord {
  id: string;
  booking_id: string;
  record_type: string;
  payment_method: string;
  amount_paise: number;
  status: string;
  external_reference?: string | null;
  verified_at?: string | null;
  notes?: string | null;
  created_at: string;
}

export interface RentalBooking {
  id: string;
  booking_code: string;
  customer_user_id: string;
  provider_id: string;
  vehicle_id: string;
  city_id: string;
  city_name?: string | null;
  start_at: string;
  end_at: string;
  rental_mode: "self_drive" | "with_driver";
  with_driver: boolean;
  pricing_unit_applied: string;
  pickup_type: string;
  pickup_address?: string | null;
  dropoff_address?: string | null;
  customer_name?: string | null;
  customer_phone?: string | null;
  customer_email?: string | null;
  special_requests?: string | null;
  status: RentalBookingStatus;
  payment_method: string;
  payment_status: string;
  base_rental_paise: number;
  weekend_peak_adjustment_paise: number;
  driver_charge_paise: number;
  extra_charges_paise: number;
  tax_paise: number;
  platform_fee_paise: number;
  discount_paise: number;
  security_deposit_paise: number;
  total_rental_paise: number;
  total_payable_paise: number;
  platform_commission_paise: number;
  provider_net_paise: number;
  pricing_snapshot: Record<string, unknown>;
  policy_snapshot?: Record<string, unknown> | null;
  rejection_reason?: string | null;
  cancellation_reason?: string | null;
  cancelled_by?: string | null;
  cancelled_at?: string | null;
  confirmed_at?: string | null;
  pickup_at?: string | null;
  completed_at?: string | null;
  provider_driver_disabled_conflict: boolean;
  provider_summary?: {
    id?: string;
    business_name?: string;
    contact_phone?: string;
    contact_email?: string;
    business_address?: string;
    is_verified?: boolean;
  } | null;
  vehicle_summary?: {
    id?: string;
    title?: string;
    manufacturer?: string;
    model?: string;
    vehicle_category?: string;
    transmission?: string;
    fuel_type?: string;
    seating_capacity?: number;
    registration_masked?: string;
    pickup_location_address?: string;
  } | null;
  status_history: Array<{
    id: string;
    previous_status?: string | null;
    new_status: string;
    actor_role: string;
    reason?: string | null;
    created_at: string;
  }>;
  payment_records: RentalPaymentRecord[];
  created_at: string;
  updated_at: string;
}

export interface ProviderDocument {
  id: string;
  application_id?: string | null;
  provider_id?: string | null;
  document_type: string;
  file_name: string;
  mime_type: string;
  file_size_bytes: number;
  storage_backend: string;
  status: string;
  rejection_reason?: string | null;
  reviewed_at?: string | null;
  created_at: string;
}

export interface ProviderProfile {
  id: string;
  user_id: string;
  primary_city_id: string;
  primary_city_name?: string | null;
  business_name: string;
  slug: string;
  business_type: string;
  owner_name: string;
  contact_phone: string;
  contact_email: string;
  business_address: string;
  description?: string | null;
  logo_url?: string | null;
  operating_hours?: Record<string, unknown> | null;
  service_areas: string[];
  service_cities: Array<{
    city_id: string;
    city_name: string;
    state: string;
    is_active: boolean;
    service_areas: string[];
  }>;
  pickup_drop_policy?: string | null;
  cancellation_policy?: string | null;
  gst_number?: string | null;
  pan_number?: string | null;
  status: "pending_activation" | "approved" | "suspended";
  is_verified: boolean;
  requires_reverification: boolean;
  suspension_reason?: string | null;
  commission_rate_override_percent?: number | null;
  approved_at?: string | null;
  documents: ProviderDocument[];
}

export interface ProviderApplicationDetail {
  id: string;
  application_code: string;
  primary_city_id: string;
  primary_city_name?: string | null;
  business_name: string;
  business_type: string;
  owner_name: string;
  mobile_number: string;
  email: string;
  business_address: string;
  service_areas: string[];
  operating_city_ids: string[];
  years_in_operation?: number | null;
  fleet_size_estimate?: number | null;
  gst_number?: string | null;
  pan_number?: string | null;
  operational_notes?: string | null;
  status: string;
  review_notes?: string | null;
  rejection_reason?: string | null;
  info_request_message?: string | null;
  reviewed_at?: string | null;
  created_at: string;
  updated_at: string;
  provider_id?: string | null;
  provider_status?: string | null;
  documents: ProviderDocument[];
  status_history: Array<{
    id: string;
    previous_status?: string | null;
    new_status: string;
    reason?: string | null;
    created_at: string;
  }>;
}

export interface RentalDispute {
  id: string;
  dispute_code: string;
  booking_id: string;
  provider_id: string;
  raised_by_user_id: string;
  raised_by_role: string;
  category: string;
  subject: string;
  description: string;
  status: string;
  resolution_notes?: string | null;
  resolved_at?: string | null;
  created_at: string;
}

export interface RentalMarketplaceSettings {
  is_marketplace_enabled: boolean;
  default_commission_percent: number;
  require_vehicle_moderation: boolean;
  max_images_per_vehicle: number;
  max_image_size_mb: number;
  allowed_categories: string[];
  default_cancellation_policy: string;
  activation_link_ttl_hours: number;
  min_rental_hours: number;
  max_rental_days: number;
  updated_at?: string | null;
}

export interface RentalAvailabilityCalendar {
  vehicle_id: string;
  is_available_toggle: boolean;
  blocks: Array<{
    id: string;
    vehicle_id: string;
    start_at: string;
    end_at: string;
    block_type: string;
    reason?: string | null;
    created_at: string;
  }>;
  bookings: Array<{
    id: string;
    booking_code: string;
    customer_name: string;
    rental_mode: string;
    status: string;
    start_at: string;
    end_at: string;
  }>;
}
