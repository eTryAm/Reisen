export interface AuthTokens {
  access_token: string;
  refresh_token: string;
  token_type: string;
  user_type: "passenger" | "captain" | "car_provider" | "admin";
  user_id: string;
  needs_mobile_number?: boolean;
  has_password?: boolean;
  full_name?: string | null;
  profile_photo_url?: string | null;
}

export interface AuthProvidersResponse {
  google_enabled: boolean;
  google_client_id: string | null;
  otp_enabled: boolean;
  password_enabled: boolean;
}

export interface OTPRequestPayload {
  mobile_number: string;
}

export interface OTPVerifyPayload {
  mobile_number: string;
  otp: string;
}

export interface PasswordRegisterPayload {
  full_name: string;
  mobile_number?: string;
  email?: string;
  password: string;
}

export interface PasswordLoginPayload {
  identifier: string;
  password: string;
}

export interface GoogleAuthPayload {
  id_token?: string;
  access_token?: string;
}

export interface CompleteOnboardingPayload {
  mobile_number: string;
  full_name?: string;
  password?: string;
}

export interface SetPasswordPayload {
  current_password?: string;
  new_password: string;
}

export interface AdminLoginPayload {
  email: string;
  password: string;
}
