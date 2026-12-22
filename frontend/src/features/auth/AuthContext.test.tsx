import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AuthProvider, useAuth } from "./AuthContext";

const userProfile = {
  id: "a11744b5-99b2-4f52-977d-7811bb1af611",
  email: "buyer@example.com",
  display_name: "Buyer",
  phone: null,
  account_status: "active",
  roles: ["customer"],
};

function AuthProbe() {
  const auth = useAuth();
  return (
    <div>
      <p role="status">{auth.status}{auth.user ? `:${auth.user.email}` : ""}</p>
      <button type="button" onClick={() => void auth.login({ email: userProfile.email, password: "correct password" })}>Sign in</button>
      <button type="button" onClick={auth.logout}>Sign out</button>
      <button type="button" onClick={auth.retrySession}>Retry session</button>
    </div>
  );
}

function response(payload: unknown, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: new Headers({ "content-type": "application/json" }),
    json: async () => payload,
  } as Response;
}

describe("AuthProvider", () => {
  it("restores the session from sessionStorage and checks the user with /auth/me", async () => {
    window.sessionStorage.setItem("pinkant.accessToken", "saved-session-token");
    const fetchMock = vi.fn().mockResolvedValue(response(userProfile));
    vi.stubGlobal("fetch", fetchMock);

    render(<AuthProvider><AuthProbe /></AuthProvider>);

    expect(await screen.findByRole("status")).toHaveTextContent("authenticated:buyer@example.com");
    expect(fetchMock).toHaveBeenCalledWith(
      `${import.meta.env.VITE_API_BASE_URL}/auth/me`,
      expect.objectContaining({ headers: expect.any(Headers), credentials: "omit" }),
    );
    const requestOptions = fetchMock.mock.calls[0]?.[1] as RequestInit;
    expect(new Headers(requestOptions.headers).get("Authorization")).toBe("Bearer saved-session-token");
  });

  it("stores the login token for this tab and clears it on logout", async () => {
    const fetchMock = vi.fn().mockResolvedValue(response({
      access_token: "new-session-token",
      token_type: "bearer",
      expires_in: 900,
      user: userProfile,
    }));
    vi.stubGlobal("fetch", fetchMock);
    render(<AuthProvider><AuthProbe /></AuthProvider>);

    fireEvent.click(await screen.findByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("authenticated:buyer@example.com"));
    expect(window.sessionStorage.getItem("pinkant.accessToken")).toBe("new-session-token");

    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(screen.getByRole("status")).toHaveTextContent("anonymous");
    expect(window.sessionStorage.getItem("pinkant.accessToken")).toBeNull();
  });

  it("clears an expired token when current-user verification returns 401", async () => {
    window.sessionStorage.setItem("pinkant.accessToken", "expired-token");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response({ detail: "Unauthorized" }, 401)));
    render(<AuthProvider><AuthProbe /></AuthProvider>);

    expect(await screen.findByRole("status")).toHaveTextContent("anonymous");
    await waitFor(() => expect(window.sessionStorage.getItem("pinkant.accessToken")).toBeNull());
  });
});
