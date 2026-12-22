import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { AppRoutes } from "./AppRoutes";
import { AuthContext, type AuthContextValue } from "../features/auth/AuthContext";
import type { UserProfile } from "../features/auth/authApi";

const customer: UserProfile = {
  id: "a11744b5-99b2-4f52-977d-7811bb1af611",
  email: "buyer@example.com",
  display_name: "Buyer",
  phone: null,
  account_status: "active",
  roles: ["customer"],
};

function authValue(user: UserProfile | null): AuthContextValue {
  return {
    accessToken: user ? "test-session-token" : null,
    user,
    status: user ? "authenticated" : "anonymous",
    error: null,
    login: async () => undefined,
    logout: () => undefined,
    retrySession: () => undefined,
  };
}

function renderRoute(path: string, user: UserProfile | null) {
  return render(
    <AuthContext.Provider value={authValue(user)}>
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
      </MemoryRouter>
    </AuthContext.Provider>,
  );
}

describe("PinkAnt route foundation", () => {
  it("renders the editorial home route and public footer", () => {
    renderRoute("/", null);
    expect(screen.getByRole("heading", { name: "Find the things that feel like you." })).toBeInTheDocument();
    expect(screen.getByRole("contentinfo")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Smart Shopping Assistant" })).toHaveAttribute("href", "/assistant");
  });

  it("keeps an unapproved customer out of the seller workspace", () => {
    renderRoute("/seller/products", customer);
    expect(screen.getByRole("heading", { name: "This workspace is not available to this account" })).toBeInTheDocument();
  });

  it("redirects unauthenticated protected visits to sign in", () => {
    renderRoute("/cart", null);
    expect(screen.getByRole("heading", { name: "Good to see you." })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign in" })).toBeInTheDocument();
  });

  it("allows the backend-approved seller role to enter seller routes", () => {
    renderRoute("/seller/products", { ...customer, roles: ["customer", "seller"] });
    expect(screen.getByRole("heading", { name: "Products and inventory" })).toBeInTheDocument();
    expect(screen.getByRole("complementary", { name: "Seller workspace navigation" })).toBeInTheDocument();
    expect(screen.queryByRole("contentinfo")).not.toBeInTheDocument();
  });

  it("keeps the administrator workspace separate from seller navigation", () => {
    renderRoute("/admin/categories", { ...customer, roles: ["admin"] });
    expect(screen.getByRole("heading", { name: "Category management" })).toBeInTheDocument();
    expect(screen.getByRole("complementary", { name: "Administration navigation" })).toBeInTheDocument();
  });

  it("exposes a keyboard-operable mobile marketplace menu", () => {
    renderRoute("/", null);
    const toggle = screen.getByRole("button", { name: "Menu" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(toggle);
    expect(screen.getByRole("button", { name: "Close" })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("navigation", { name: "Mobile marketplace" })).toBeVisible();
  });
});
