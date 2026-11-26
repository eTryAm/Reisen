export interface AuthTokens {
  access_token: string;
  refresh_token: string;
  token_type: string;
  user_type: "passenger" | "captain" | "admin";
  user_id: string;
}

export interface OTPRequestPayload {
  mobile_number: string;
}

export interface OTPVerifyPayload {
  mobile_number: string;
  otp: string;
}

export interface AdminLoginPayload {
  email: string;
  password: string;
  totp_code: string;
}
