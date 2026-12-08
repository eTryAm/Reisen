export type UserType = "passenger" | "captain" | "car_provider" | "admin";

export interface User {
  id: string;
  mobile_number?: string | null;
  email?: string | null;
  full_name?: string | null;
  profile_photo_url?: string | null;
  needs_mobile_number?: boolean;
  has_password?: boolean;
  has_google?: boolean;
  user_type: UserType;
  is_active: boolean;
  is_verified: boolean;
  created_at: string;
}

export interface Passenger {
  id: string;
  user_id: string;
  full_name?: string | null;
  mobile_number?: string | null;
  total_rides: number;
  rating_average: number;
  is_blocked: boolean;
  emergency_contacts?: EmergencyContact[];
}

export interface EmergencyContact {
  id?: string;
  name: string;
  mobile_number: string;
  relationship?: string;
}

export interface PassengerProfile {
  id: string;
  user_id: string;
  mobile_number?: string | null;
  email?: string | null;
  full_name?: string | null;
  gender?: string | null;
  date_of_birth?: string | null;
  profile_photo_url?: string | null;
  total_rides: number;
  rating_average: number;
  rating_count: number;
  is_blocked: boolean;
  created_at: string;
}

export type SavedLocationType = "home" | "work" | "other";

export interface SavedLocation {
  id: string;
  passenger_id: string;
  label: string;
  location_type: SavedLocationType;
  address: string;
  latitude: number;
  longitude: number;
  place_id?: string | null;
  created_at: string;
}

export interface RecentSearch {
  id: string;
  query_text: string;
  formatted_address: string;
  latitude: number;
  longitude: number;
  place_id?: string | null;
  searched_at: string;
}

export interface AutocompletePrediction {
  place_id: string;
  description: string;
  main_text?: string;
  secondary_text?: string;
  latitude?: number | null;
  longitude?: number | null;
  result_type?: string | null;
  distance_km?: number | null;
}

export interface SOSHelpline {
  name: string;
  number: string;
}

export interface SOSAlertResponse {
  id: string;
  status: string;
  alert_delivered: boolean;
  message: string;
  emergency_helplines: SOSHelpline[];
  recorded_contacts_count: number;
  created_at: string;
}

export interface VehicleCategory {
  id: string;
  slug: string;
  name: string;
  display_name: string;
  tagline?: string | null;
  description?: string | null;
  icon_key: string;
  capacity: number;
  is_active: boolean;
  is_coming_soon: boolean;
  is_booking_enabled: boolean;
  is_bookable: boolean;
  area_available: boolean;
  availability_reason_code?: string | null;
  availability_message?: string | null;
  sort_order: number;
  required_documents?: string[];
  captain_eligibility_requirements?: Record<string, unknown>;
  default_eta_minutes?: number;
  eta_speed_multiplier?: number;
  fare_defaults?: Partial<FareConfiguration> | null;
  metadata?: Record<string, unknown>;
  created_at?: string;
  updated_at?: string;
}

export interface VehicleCategoryAvailabilityRule {
  id: string;
  vehicle_category_id: string;
  city_id: string;
  zone_id?: string | null;
  city_name?: string | null;
  zone_name?: string | null;
  is_available: boolean;
  notes?: string | null;
  created_at: string;
  updated_at: string;
}

export interface RideCategoryEstimateItem {
  vehicle_category_id: string;
  vehicle_category_slug: string;
  name: string;
  display_name: string;
  tagline?: string | null;
  description?: string | null;
  icon_key: string;
  capacity: number;
  is_active: boolean;
  is_coming_soon: boolean;
  is_bookable: boolean;
  area_available: boolean;
  availability_reason_code: string;
  availability_message: string;
  sort_order: number;
  estimated_arrival_minutes?: number | null;
  available_captains_count: number;
  estimated_distance_km: number;
  estimated_duration_minutes: number;
  fare_configuration_id?: string | null;
  fare_configuration_name?: string | null;
  pricing_scope?: string | null;
  fare_config_version?: number;
  currency: string;
  base_fare_paise: number;
  distance_fare_paise: number;
  per_minute_fare_paise: number;
  time_fare_paise: number;
  booking_fee_paise: number;
  minimum_fare_paise: number;
  minimum_fare_adjustment_paise: number;
  min_distance_km: number;
  waiting_charge_per_min_paise: number;
  free_waiting_minutes: number;
  cancellation_charge_paise: number;
  rounding_unit_paise: number;
  surge_multiplier: number;
  promo_code?: string | null;
  promo_discount_paise: number;
  promo_error?: string | null;
  estimated_fare_paise: number;
}

export interface MultiCategoryRideEstimatesResponse {
  is_serviceable: boolean;
  route_available: boolean;
  reason_code: string;
  validation_message: string;
  city_id?: string | null;
  city_name?: string | null;
  pickup_zone_id?: string | null;
  pickup_zone_name?: string | null;
  destination_zone_id?: string | null;
  destination_zone_name?: string | null;
  estimated_distance_km: number;
  estimated_duration_minutes: number;
  distance_meters?: number | null;
  duration_seconds?: number | null;
  route_polyline?: string | null;
  route_coordinates?: number[][] | null;
  distance_source?: string | null;
  currency: string;
  categories: RideCategoryEstimateItem[];
}

export interface RideEstimate {
  is_serviceable: boolean;
  route_available?: boolean;
  fare_type?: string;
  reason_code: string;
  validation_message: string;
  city_id?: string | null;
  city_name?: string | null;
  pickup_zone_id?: string | null;
  pickup_zone_name?: string | null;
  destination_zone_id?: string | null;
  destination_zone_name?: string | null;
  vehicle_category_id?: string | null;
  vehicle_category_slug?: string;
  vehicle_category_name?: string;
  is_bookable?: boolean;
  area_available?: boolean;
  estimated_arrival_minutes?: number | null;
  available_captains_count?: number;
  estimated_distance_km: number;
  estimated_duration_minutes: number;
  distance_meters?: number | null;
  duration_seconds?: number | null;
  route_polyline?: string | null;
  route_coordinates?: number[][] | null;
  distance_source?: string | null;
  currency: string;
  fare_configuration_id?: string | null;
  fare_configuration_name?: string | null;
  pricing_scope?: string | null;
  fare_config_version?: number;
  base_fare_paise: number;
  distance_fare_paise: number;
  per_minute_fare_paise?: number;
  time_fare_paise?: number;
  booking_fee_paise?: number;
  minimum_fare_paise: number;
  minimum_fare_adjustment_paise: number;
  min_distance_km?: number;
  waiting_charge_per_min_paise: number;
  free_waiting_minutes: number;
  cancellation_charge_paise: number;
  rounding_unit_paise?: number;
  surge_multiplier?: number;
  promo_code?: string | null;
  promo_discount_paise: number;
  promo_error?: string | null;
  estimated_fare_paise: number;
}

export interface ActiveRideRequest {
  id: string;
  ride_id?: string | null;
  passenger_id: string;
  city_id?: string | null;
  city_name?: string | null;
  vehicle_category_id?: string | null;
  vehicle_category_slug?: string;
  vehicle_category_name?: string;
  pickup_zone_name?: string | null;
  destination_zone_name?: string | null;
  pickup_latitude: number;
  pickup_longitude: number;
  pickup_address: string;
  destination_latitude: number;
  destination_longitude: number;
  destination_address: string;
  estimated_distance_km: number;
  estimated_duration_minutes: number;
  estimated_fare_paise: number;
  final_fare_paise?: number | null;
  fare_breakdown_snapshot?: Record<string, unknown> | null;
  route_coordinates?: number[][] | null;
  start_otp?: string | null;
  captain?: AssignedCaptainInfo | null;
  assigned_at?: string | null;
  captain_arrived_at?: string | null;
  ride_started_at?: string | null;
  ride_completed_at?: string | null;
  status: RideStatus | string;
  created_at: string;
  expires_at?: string | null;
}

export interface PassengerRideItem {
  id: string;
  request_id?: string;
  ride_id?: string | null;
  passenger_id?: string;
  captain_id?: string | null;
  city_name?: string | null;
  vehicle_category_slug?: string;
  vehicle_category_name?: string;
  pickup_zone_name?: string | null;
  destination_zone_name?: string | null;
  pickup_address?: string | null;
  destination_address?: string | null;
  estimated_distance_km?: number | null;
  actual_distance_km?: number | null;
  estimated_duration_minutes?: number | null;
  actual_duration_minutes?: number | null;
  estimated_fare_paise?: number | null;
  final_fare_paise?: number | null;
  cancel_reason?: string | null;
  status: RideStatus | string;
  created_at: string;
  ride_completed_at?: string | null;
  cancelled_at?: string | null;
}

export interface RideReceipt {
  request_id: string;
  ride_id?: string | null;
  status: string;
  city_name?: string | null;
  vehicle_category_slug?: string;
  vehicle_category_name?: string;
  pickup_address?: string | null;
  destination_address?: string | null;
  pickup_zone_name?: string | null;
  destination_zone_name?: string | null;
  distance_km: number;
  duration_minutes: number;
  pricing_policy_name: string;
  base_fare_paise: number;
  distance_fare_paise: number;
  time_fare_paise?: number;
  booking_fee_paise?: number;
  waiting_fare_paise: number;
  minimum_fare_adjustment_paise: number;
  promo_discount_paise: number;
  final_fare_paise: number;
  currency: string;
  payment_method: string;
  created_at: string;
  ride_started_at?: string | null;
  ride_completed_at?: string | null;
  cancelled_at?: string | null;
  support_phone: string;
  support_email: string;
}

export type CaptainStatus =
  | "pending_verification"
  | "approved"
  | "rejected"
  | "suspended";

export type DocumentStatus =
  | "not_submitted"
  | "submitted"
  | "under_review"
  | "approved"
  | "rejected";

export interface CaptainDocument {
  id: string;
  captain_id?: string;
  document_type: string;
  document_number?: string;
  file_url?: string | null;
  file_name?: string | null;
  mime_type?: string | null;
  file_size_bytes?: number | null;
  status: DocumentStatus;
  rejection_reason?: string | null;
  submitted_at?: string | null;
  reviewed_at?: string | null;
  created_at?: string;
}

export interface CaptainVehicle {
  id: string;
  registration_number: string;
  make: string;
  model: string;
  color: string;
  year: number;
  vehicle_type: string;
  vehicle_category_id?: string | null;
  vehicle_category_slug?: string | null;
  vehicle_category_name?: string | null;
  approval_status?: "pending_verification" | "approved" | "rejected" | string;
  rejection_reason?: string | null;
  approved_at?: string | null;
  is_active: boolean;
}

export interface Captain {
  id: string;
  user_id: string;
  city_id?: string | null;
  city_name?: string | null;
  full_name?: string | null;
  mobile_number?: string | null;
  email?: string | null;
  status: CaptainStatus;
  is_online: boolean;
  is_available: boolean;
  current_latitude?: number | null;
  current_longitude?: number | null;
  total_rides: number;
  total_earnings_paise?: number;
  outstanding_dues_paise?: number;
  rating_average: number;
  rating_count?: number;
  online_block_reason?: string | null;
  has_driving_license?: boolean;
  no_license_sanction?: string | null;
  no_license_statement?: string | null;
  kyc_declaration_accepted?: boolean;
  kyc_declaration_text?: string | null;
  kyc_declaration_accepted_at?: string | null;
  kyc_declaration_ip?: string | null;
  kyc_complete?: boolean;
  documents_status?: DocumentStatus;
  documents?: CaptainDocument[];
  vehicles?: CaptainVehicle[];
  vehicle_registration?: string | null;
  vehicle_model?: string | null;
  created_at?: string;
}

export interface CaptainDetail {
  id: string;
  user_id: string;
  city_id?: string | null;
  city_name?: string | null;
  full_name?: string | null;
  mobile_number?: string | null;
  email?: string | null;
  status: CaptainStatus;
  is_online: boolean;
  is_available: boolean;
  current_latitude?: number | null;
  current_longitude?: number | null;
  total_rides: number;
  total_earnings_paise: number;
  outstanding_dues_paise: number;
  rating_average: number;
  rating_count: number;
  online_block_reason?: string | null;
  has_driving_license?: boolean;
  no_license_sanction?: string | null;
  no_license_statement?: string | null;
  kyc_declaration_accepted?: boolean;
  kyc_declaration_text?: string | null;
  kyc_declaration_accepted_at?: string | null;
  kyc_declaration_ip?: string | null;
  kyc_complete?: boolean;
  documents: CaptainDocument[];
  vehicles: CaptainVehicle[];
  created_at: string;
}

export interface CaptainRideOffer {
  request_id: string;
  city_name?: string | null;
  vehicle_category_id?: string | null;
  vehicle_category_slug?: string;
  vehicle_category_name?: string;
  pickup_zone_name?: string | null;
  destination_zone_name?: string | null;
  passenger_masked_name: string;
  pickup_address: string;
  pickup_latitude: number;
  pickup_longitude: number;
  destination_address: string;
  destination_latitude: number;
  destination_longitude: number;
  estimated_distance_km: number;
  estimated_duration_minutes: number;
  estimated_fare_paise: number;
  estimated_earning_paise: number;
  route_coordinates?: number[][] | null;
  created_at: string;
  expires_at?: string | null;
  seconds_remaining: number;
}

export interface CaptainActiveRide {
  ride_id: string;
  request_id: string;
  status: RideStatus | string;
  city_name?: string | null;
  vehicle_category_id?: string | null;
  vehicle_category_slug?: string;
  vehicle_category_name?: string;
  pickup_zone_name?: string | null;
  destination_zone_name?: string | null;
  passenger_masked_name: string;
  passenger_mobile_number?: string | null;
  passenger_rating?: number | null;
  pickup_address: string;
  pickup_latitude: number;
  pickup_longitude: number;
  destination_address: string;
  destination_latitude: number;
  destination_longitude: number;
  estimated_distance_km: number;
  estimated_duration_minutes: number;
  estimated_fare_paise: number;
  final_fare_paise?: number | null;
  commission_paise?: number | null;
  captain_earning_paise?: number | null;
  route_coordinates?: number[][] | null;
  assigned_at?: string | null;
  captain_arrived_at?: string | null;
  ride_started_at?: string | null;
  ride_completed_at?: string | null;
}

export interface CaptainRideHistoryItem {
  id: string;
  request_id: string;
  ride_id?: string | null;
  status: RideStatus | string;
  pickup_address: string;
  destination_address: string;
  estimated_distance_km?: number | null;
  estimated_fare_paise: number;
  final_fare_paise: number;
  captain_earning_paise?: number | null;
  commission_paise?: number | null;
  created_at: string;
  ride_completed_at?: string | null;
}

export interface CaptainCashCollectionItem {
  ride_id: string;
  request_id?: string | null;
  pickup_address?: string | null;
  destination_address?: string | null;
  total_fare_paise: number;
  commission_paise: number;
  captain_earning_paise: number;
  collected_at: string;
}

export interface AssignedCaptainInfo {
  id: string;
  full_name?: string | null;
  mobile_number?: string | null;
  rating_average?: number | null;
  total_rides?: number | null;
  current_latitude?: number | null;
  current_longitude?: number | null;
  location_updated_at?: string | null;
  is_location_stale?: boolean;
  vehicle_registration?: string | null;
  vehicle_make?: string | null;
  vehicle_model?: string | null;
  vehicle_color?: string | null;
  vehicle_category_slug?: string | null;
  vehicle_category_name?: string | null;
}

export interface NearbyCaptain {
  captain_id: string;
  latitude: number;
  longitude: number;
  bearing?: number | null;
  distance_km: number;
  updated_at?: string | null;
  is_stale?: boolean;
  vehicle_category_slug?: string | null;
  vehicle_category_name?: string | null;
}

export interface MapsClientConfig {
  tile_url?: string | null;
  tile_attribution: string;
  tile_configured: boolean;
  captain_location_interval_seconds: number;
  captain_min_move_meters: number;
  captain_stale_seconds: number;
  routing_profile: string;
  environment: string;
}

export interface RouteStep {
  instruction: string;
  street_name?: string | null;
  distance_meters: number;
  duration_seconds: number;
  maneuver_type?: number | null;
}

export interface RouteCalculationResult {
  distanceMeters: number;
  durationSeconds: number;
  distance_km: number;
  duration_minutes: number;
  geometry: {
    type: string;
    coordinates: number[][];
  };
  route_coordinates: number[][];
  steps?: RouteStep[];
  provider: string;
  profile?: string;
}

// ============================================================================
// Milestone 2: Geographic Management, Cities, Zones, Compliance & Pricing
// ============================================================================

export type ZoneType = "standard" | "airport" | "restricted";

export type ComplianceRecordType =
  | "aggregator_license"
  | "motorcycle_permit"
  | "vehicle_eligibility"
  | "insurance_requirement"
  | "captain_eligibility"
  | "safety_requirement"
  | "operational_restriction"
  | "other";

export interface CitySettings {
  id: string;
  city_id: string;
  default_language: string;
  supported_languages: string[];
  currency: string;
  max_ride_distance_km: number;
  min_ride_distance_km: number;
  captain_search_radius_km: number;
  request_expiry_seconds: number;
  max_assignment_attempts: number;
  allow_inter_zone_rides: boolean;
}

export interface ComplianceSummary {
  required_total: number;
  required_compliant: number;
  expired_count: number;
  ready_for_authorization: boolean;
  categories?: Record<string, boolean>;
}

export interface ComplianceRecord {
  id: string;
  city_id: string;
  record_type: ComplianceRecordType | string;
  title: string;
  description?: string | null;
  is_required: boolean;
  is_compliant: boolean;
  document_reference?: string | null;
  document_url?: string | null;
  approved_at?: string | null;
  valid_from?: string | null;
  valid_until?: string | null;
  verified_by?: string | null;
  verified_at?: string | null;
  notes?: string | null;
  created_at?: string;
  updated_at?: string;
}

export interface City {
  id: string;
  name: string;
  state: string;
  country: string;
  slug: string;
  timezone: string;
  operating_hours?: string;
  operating_hours_start?: string | null;
  operating_hours_end?: string | null;
  is_active: boolean;
  is_operationally_authorized: boolean;
  authorized_by?: string | null;
  authorized_at?: string | null;
  zones_count?: number;
  captains_count?: number;
  active_rides_count?: number;
  compliance_summary?: ComplianceSummary;
  settings?: CitySettings | null;
  created_at?: string;
}

export interface ServiceZone {
  id: string;
  city_id: string;
  name: string;
  slug: string;
  description?: string | null;
  is_active: boolean;
  allows_pickup: boolean;
  allows_dropoff: boolean;
  zone_type: ZoneType;
  operating_hours_start?: string | null;
  operating_hours_end?: string | null;
  coordinates?: number[][] | null; // [[lng, lat], ...]
  geojson?: { type: string; coordinates: number[][][] } | null;
  created_at?: string;
}

export interface ZoneCaptainAvailability {
  zone_id: string;
  zone_name: string;
  zone_type: ZoneType | string;
  is_active: boolean;
  online_captains: number;
  available_captains: number;
}

export interface CityPerformance {
  city_id: string;
  city_name: string;
  total_captains: number;
  online_captains: number;
  approved_captains: number;
  total_zones: number;
  active_zones: number;
  total_rides: number;
  active_rides: number;
  completed_rides: number;
  total_revenue_paise: number;
}

export interface CityAdminAssignment {
  id?: string;
  user_id: string;
  city_id: string;
  role_id?: string;
  role_name: string;
  email?: string | null;
  full_name?: string | null;
  mobile_number?: string | null;
  assigned_at?: string | null;
}

export interface FareConfiguration {
  id?: string;
  city_id?: string | null;
  zone_id?: string | null;
  vehicle_category_id?: string | null;
  vehicle_category_slug?: string | null;
  vehicle_category_name?: string | null;
  name: string;
  base_fare_paise: number;
  per_km_fare_paise: number;
  per_minute_fare_paise?: number;
  booking_fee_paise?: number;
  minimum_fare_paise: number;
  min_distance_km?: number;
  waiting_charge_per_min_paise: number;
  cancellation_charge_paise: number;
  free_waiting_minutes: number;
  rounding_unit_paise?: number;
  surge_multiplier?: number;
  config_version?: number;
  is_active?: boolean;
  effective_from?: string;
  effective_until?: string | null;
}

export interface CommissionConfiguration {
  id?: string;
  city_id?: string | null;
  commission_rate_percent: number;
  minimum_commission_paise: number;
  is_active?: boolean;
  effective_from?: string;
  effective_until?: string | null;
}

export interface CityPricing {
  city_id: string;
  active_fare_config?: FareConfiguration | null;
  active_commission_config?: CommissionConfiguration | null;
  fare_history?: FareConfiguration[];
  commission_history?: CommissionConfiguration[];
}

export interface CoverageZoneSummary {
  id: string;
  name: string;
  slug?: string;
  zone_type: ZoneType | string;
  allows_pickup: boolean;
  allows_dropoff: boolean;
  is_active: boolean;
  operating_hours_start?: string | null;
  operating_hours_end?: string | null;
}

export interface CoverageCheckResult {
  covered: boolean;
  city?: {
    id: string;
    name: string;
    slug: string;
    is_active: boolean;
    is_operationally_authorized: boolean;
  } | null;
  is_city_authorized?: boolean;
  is_city_active?: boolean;
  within_operating_hours?: boolean;
  zones: CoverageZoneSummary[];
  message?: string;
}

export interface TripGeographyValidation {
  is_valid: boolean;
  reason_code: string;
  message: string;
  city_id?: string | null;
  city_name?: string | null;
  pickup_zone_id?: string | null;
  pickup_zone_name?: string | null;
  destination_zone_id?: string | null;
  destination_zone_name?: string | null;
  straight_line_distance_km?: number | null;
}

export interface AdminRoleSummary {
  id: string;
  name: string;
  description?: string | null;
}

// ============================================================================
// Rides, Fare, Support & Admin Dashboard
// ============================================================================

export type RideStatus =
  | "REQUESTED"
  | "SEARCHING_CAPTAIN"
  | "CAPTAIN_ASSIGNED"
  | "CAPTAIN_ARRIVING"
  | "CAPTAIN_ARRIVED"
  | "IN_PROGRESS"
  | "COMPLETED"
  | "CANCELLED_BY_PASSENGER"
  | "CANCELLED_BY_CAPTAIN"
  | "CANCELLED_BY_ADMIN"
  | "NO_CAPTAIN_AVAILABLE"
  | "EXPIRED";

export interface RideRequest {
  id: string;
  passenger_id: string;
  pickup_latitude: number;
  pickup_longitude: number;
  pickup_address: string;
  destination_latitude: number;
  destination_longitude: number;
  destination_address: string;
  estimated_distance_km: number;
  estimated_duration_minutes: number;
  estimated_fare_paise: number;
  status: RideStatus;
  created_at: string;
}

export interface Ride {
  id: string;
  request_id: string;
  passenger_id: string;
  captain_id?: string | null;
  passenger_name?: string;
  captain_name?: string;
  city_name?: string;
  vehicle_category_slug?: string;
  vehicle_category_name?: string;
  pickup_address: string;
  destination_address: string;
  pickup_latitude?: number;
  pickup_longitude?: number;
  destination_latitude?: number;
  destination_longitude?: number;
  status: RideStatus;
  distance_km?: number;
  duration_minutes?: number;
  assigned_at?: string | null;
  ride_started_at?: string | null;
  ride_completed_at?: string | null;
  final_fare_paise: number;
  commission_paise?: number;
  captain_earning_paise?: number;
  created_at: string;
}

export interface FareEstimate {
  base_fare_paise: number;
  distance_fare_paise: number;
  waiting_fare_paise?: number;
  discount_paise?: number;
  total_fare_paise: number;
  distance_km: number;
  duration_minutes: number;
}

export interface LocationUpdate {
  captain_id: string;
  latitude: number;
  longitude: number;
  accuracy_meters: number;
  timestamp: string;
}

export interface SupportTicket {
  id: string;
  ticket_number: string;
  category: string;
  subject: string;
  status: string;
  priority: string;
  passenger_name?: string | null;
  captain_name?: string | null;
  ride_id?: string | null;
  created_at: string;
}

export interface SupportTicketMessage {
  id: string;
  sender_id: string;
  sender_name?: string | null;
  sender_role?: string | null;
  message: string;
  is_internal_note: boolean;
  created_at: string;
}

export interface SupportTicketDetail extends SupportTicket {
  messages: SupportTicketMessage[];
}

export interface NotificationItem {
  id: string;
  channel: string;
  subject: string;
  body: string;
  status: string;
  read_at?: string | null;
  created_at: string;
}

export interface FinancialSummary {
  total_gross_fare_paise: number;
  total_commission_paise: number;
  total_captain_payout_paise: number;
  outstanding_captain_dues_paise: number;
  settled_total_paise: number;
  pending_settlements_count: number;
  collections_count: number;
  today_gross_fare_paise: number;
  today_commission_paise: number;
}

export interface FinancialLedgerEntry {
  id: string;
  entity_type: string;
  entity_id: string;
  transaction_type: string;
  ride_id?: string | null;
  amount_paise: number;
  balance_after_paise: number;
  description: string;
  created_at: string;
}

export interface CashCollectionItem {
  id: string;
  ride_id: string;
  captain_id: string;
  captain_name?: string | null;
  passenger_id: string;
  total_fare_paise: number;
  commission_paise: number;
  captain_earning_paise: number;
  collected_at: string;
  confirmed_at?: string | null;
}

export interface CaptainDueItem {
  captain_id: string;
  full_name?: string | null;
  mobile_number?: string | null;
  city_name?: string | null;
  total_rides: number;
  total_earnings_paise: number;
  outstanding_dues_paise: number;
}

export interface SettlementItem {
  id: string;
  captain_id: string;
  captain_name?: string | null;
  captain_mobile?: string | null;
  period_start: string;
  period_end: string;
  total_rides: number;
  total_fare_paise: number;
  total_commission_paise: number;
  total_adjustments_paise: number;
  net_payable_paise: number;
  status: string;
  settled_at?: string | null;
  created_at: string;
  notes?: string | null;
}

export interface DispatchQRConfig {
  qr_configured: boolean;
  qr_image_data?: string | null;
  upi_id?: string | null;
  payee_name?: string | null;
  payment_note?: string | null;
  updated_at?: string | null;
}

export interface WeeklyDispatchItem {
  id: string;
  captain_id: string;
  captain_name?: string | null;
  captain_mobile?: string | null;
  city_name?: string | null;
  settlement_id?: string | null;
  week_key: string;
  week_label: string;
  period_start: string;
  period_end: string;
  amount_paise: number;
  paid_confirmed: boolean;
  utr_reference: string;
  payment_method: string;
  has_proof_image: boolean;
  proof_image_data?: string | null;
  captain_note?: string | null;
  status: "submitted" | "approved" | "rejected";
  submitted_at: string;
  reviewed_at?: string | null;
  admin_note?: string | null;
  rejection_reason?: string | null;
}

export interface CaptainWeeklyDispatchOverview {
  week_key: string;
  week_label: string;
  period_start: string;
  period_end: string;
  outstanding_dues_paise: number;
  this_week_commission_paise: number;
  this_week_approved_paise: number;
  dispatch_done_this_week: boolean;
  qr_config: DispatchQRConfig;
  pending_submission?: WeeklyDispatchItem | null;
  latest_submission?: WeeklyDispatchItem | null;
  recent_dispatches: WeeklyDispatchItem[];
}

export interface PromotionItem {
  id: string;
  code: string;
  description?: string | null;
  discount_type: "fixed" | "percentage";
  discount_value_paise?: number | null;
  discount_percent?: number | null;
  minimum_fare_paise: number;
  maximum_discount_paise?: number | null;
  start_at: string;
  end_at: string;
  usage_limit?: number | null;
  usage_count: number;
  city_id?: string | null;
  is_active: boolean;
  created_at?: string;
}

export interface AdminPassengerItem {
  id: string;
  user_id: string;
  full_name?: string | null;
  mobile_number?: string | null;
  email?: string | null;
  total_rides: number;
  rating_average: number;
  rating_count: number;
  is_blocked: boolean;
  block_reason?: string | null;
  created_at: string;
}

export interface AdminReportCityRow {
  city_id: string;
  city_name: string;
  rides_count: number;
  completed_count: number;
  gross_fare_paise: number;
  commission_paise: number;
  captains_count: number;
  active_zones_count: number;
}

export interface AdminReportOverview {
  total_rides: number;
  completed_rides: number;
  cancelled_rides: number;
  gross_fare_paise: number;
  total_commission_paise: number;
  cities: AdminReportCityRow[];
}

export interface AdminActivityLogItem {
  id: string;
  admin_user_id: string;
  admin_name?: string | null;
  action_type: string;
  description: string;
  affected_entity_type?: string | null;
  affected_entity_id?: string | null;
  city_id?: string | null;
  created_at: string;
}

export interface AdminDashboardStats {
  total_passengers: number;
  total_captains: number;
  approved_captains: number;
  pending_approvals: number;
  total_rides: number;
  active_rides: number;
  completed_today: number;
  cancelled_today: number;
  platform_commission_today_paise: number;
  total_fare_today_paise: number;
  outstanding_settlements_paise: number;
  pending_requests_count?: number;
  available_captains_count?: number;
}

export interface CaptainEarningsSummary {
  total_earned_paise: number;
  month_earned_paise: number;
  week_earned_paise: number;
  today_earned_paise: number;
  outstanding_dues_paise: number;
  today_rides_count: number;
  total_rides?: number;
  today_hours_online: number;
  currency?: string;
  recent_collections?: CaptainCashCollectionItem[];
}

export interface ApiResponse<T> {
  data: T;
  message?: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  size: number;
  pages: number;
}
