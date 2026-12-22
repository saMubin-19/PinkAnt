import { apiRequest } from "../../lib/api/client";

export type UserProfile = {
  id: string;
  email: string;
  display_name: string;
  phone: string | null;
  account_status: string;
  roles: string[];
};

export type LoginResult = {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: UserProfile;
};

export type LoginCredentials = { email: string; password: string };
export type RegistrationDetails = {
  email: string;
  password: string;
  display_name: string;
  phone?: string;
};

export function loginRequest(credentials: LoginCredentials): Promise<LoginResult> {
  return apiRequest<LoginResult>("/auth/login", {
    method: "POST",
    body: credentials,
  });
}

export function getCurrentUser(token: string, signal?: AbortSignal): Promise<UserProfile> {
  return apiRequest<UserProfile>("/auth/me", { token, signal });
}

export function registerCustomer(details: RegistrationDetails): Promise<UserProfile> {
  return apiRequest<UserProfile>("/auth/register", {
    method: "POST",
    body: details,
  });
}
