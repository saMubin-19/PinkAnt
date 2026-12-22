import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthContext, type AuthContextValue } from "../../features/auth/AuthContext";
import type { UserProfile } from "../../features/auth/authApi";
import { MarketplaceNavigation } from "./MarketplaceNavigation";

const cartApi = vi.hoisted(() => ({
  getCustomerCarts: vi.fn(),
  CART_UPDATED_EVENT: "pinkant:cart-updated",
}));
vi.mock("../../features/cart/cartApi", () => cartApi);

const customer: UserProfile = {
  id: "customer-id",
  email: "buyer@example.com",
  display_name: "Buyer",
  phone: null,
  account_status: "active",
  roles: ["customer"],
};

function authValue(user: UserProfile | null): AuthContextValue {
  return {
    accessToken: user ? "buyer-token" : null,
    user,
    status: user ? "authenticated" : "anonymous",
    error: null,
    login: async () => undefined,
    logout: () => undefined,
    retrySession: () => undefined,
  };
}

function renderNavigation(user: UserProfile | null) {
  return render(
    <AuthContext.Provider value={authValue(user)}>
      <MemoryRouter><MarketplaceNavigation /></MemoryRouter>
    </AuthContext.Provider>,
  );
}

beforeEach(() => cartApi.getCustomerCarts.mockReset().mockResolvedValue({ carts: [] }));

describe("marketplace cart navigation", () => {
  it("loads the authenticated customer's total item count and refreshes after cart changes", async () => {
    cartApi.getCustomerCarts
      .mockResolvedValueOnce({ carts: [{ items: [{ quantity: 2 }], currency: "BDT" }, { items: [{ quantity: 1 }], currency: "USD" }] })
      .mockResolvedValueOnce({ carts: [{ items: [{ quantity: 4 }], currency: "BDT" }] });
    renderNavigation(customer);

    expect(await screen.findByRole("link", { name: "Shopping cart, 3 items" })).toBeInTheDocument();
    window.dispatchEvent(new Event("pinkant:cart-updated"));
    await waitFor(() => expect(screen.getByRole("link", { name: "Shopping cart, 4 items" })).toBeInTheDocument());
    expect(cartApi.getCustomerCarts).toHaveBeenCalledTimes(2);
  });

  it("does not request or display a cart count for unauthenticated visitors", () => {
    renderNavigation(null);
    expect(screen.getByRole("link", { name: "Shopping cart" })).toBeInTheDocument();
    expect(cartApi.getCustomerCarts).not.toHaveBeenCalled();
  });
});
