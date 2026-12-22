import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthContext, type AuthContextValue } from "../auth/AuthContext";
import type { UserProfile } from "../auth/authApi";
import { CartPage } from "./CartPage";
import type { CartCollectionRead, CartRead } from "./cartApi";

const cartApi = vi.hoisted(() => ({
  getCustomerCarts: vi.fn(),
  updateCartItemQuantity: vi.fn(),
  removeCartItem: vi.fn(),
}));
vi.mock("./cartApi", () => cartApi);

const buyer: UserProfile = {
  id: "buyer-id",
  email: "buyer@example.com",
  display_name: "Buyer",
  phone: null,
  account_status: "active",
  roles: ["customer"],
};

function makeCart(currency: "BDT" | "USD", overrides: Partial<CartRead> = {}): CartRead {
  const price = currency === "BDT" ? "1250.00" : "24.50";
  const product = currency === "BDT" ? "Classic cotton tee" : "Wireless headphones";
  return {
    id: `${currency}-cart`,
    currency,
    items: [{
      id: `${currency}-item`,
      product_id: `${currency}-product`,
      product_name: product,
      sku: `${currency.toLowerCase()}-sku`,
      seller_public_name: "North Studio",
      images: [],
      currency,
      quantity: 1,
      unit_price: price,
      line_total: price,
      available_quantity: 4,
      is_available: true,
    }],
    subtotal: price,
    total: price,
    updated_at: "2026-12-01T12:00:00Z",
    ...overrides,
  };
}

function authValue(user: UserProfile | null = buyer): AuthContextValue {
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

function renderCart(initialAuth = authValue()) {
  return render(
    <AuthContext.Provider value={initialAuth}>
      <MemoryRouter><CartPage /></MemoryRouter>
    </AuthContext.Provider>,
  );
}

function includesFormattedMoney(expected: string) {
  return (content: string | null) => (content ?? "").replace(/\u00a0/g, " ").includes(expected);
}

beforeEach(() => {
  cartApi.getCustomerCarts.mockReset().mockResolvedValue({ carts: [] });
  cartApi.updateCartItemQuantity.mockReset();
  cartApi.removeCartItem.mockReset();
});

describe("customer cart page", () => {
  it("shows product detail, branded image fallback, server totals and separate currencies", async () => {
    cartApi.getCustomerCarts.mockResolvedValue({ carts: [makeCart("BDT"), makeCart("USD")] });
    renderCart();

    expect(await screen.findByRole("heading", { name: "BDT cart" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "USD cart" })).toBeInTheDocument();
    expect(screen.getAllByText("Sold by North Studio")).toHaveLength(2);
    expect(screen.getByRole("img", { name: "Classic cotton tee image unavailable" })).toBeInTheDocument();
    expect(screen.getAllByText(includesFormattedMoney("BDT 1,250.00"))).toHaveLength(4);
    expect(screen.getAllByText(includesFormattedMoney("USD 24.50"))).toHaveLength(4);
    expect(screen.getAllByText(/Shipping is calculated separately for each seller/)).toHaveLength(2);
    expect(cartApi.getCustomerCarts).toHaveBeenCalledWith("buyer-token", expect.any(AbortSignal));
  });

  it("updates quantity and renders the replacement server calculation", async () => {
    const updated = makeCart("BDT", {
      items: [{ ...makeCart("BDT").items[0]!, quantity: 3, line_total: "3750.00" }],
      subtotal: "3750.00",
      total: "3750.00",
    });
    cartApi.getCustomerCarts.mockResolvedValue({ carts: [makeCart("BDT")] });
    cartApi.updateCartItemQuantity.mockResolvedValue(updated);
    renderCart();
    const section = (await screen.findByRole("heading", { name: "BDT cart" })).closest("section")!;
    fireEvent.change(within(section).getByLabelText("Quantity"), { target: { value: "3" } });
    fireEvent.click(within(section).getByRole("button", { name: "Update" }));

    await waitFor(() => expect(cartApi.updateCartItemQuantity).toHaveBeenCalledWith("BDT-item", 3, "buyer-token"));
    expect(within(section).getAllByText(includesFormattedMoney("BDT 3,750.00"))).toHaveLength(3);
    expect(within(section).getByLabelText("Quantity")).toHaveValue(3);
  });

  it("rejects a quantity above available stock before sending an update", async () => {
    const limited = makeCart("BDT", {
      items: [{ ...makeCart("BDT").items[0]!, available_quantity: 2 }],
    });
    cartApi.getCustomerCarts.mockResolvedValue({ carts: [limited] });
    renderCart();
    const section = (await screen.findByRole("heading", { name: "BDT cart" })).closest("section")!;
    fireEvent.change(within(section).getByLabelText("Quantity"), { target: { value: "3" } });
    fireEvent.submit(within(section).getByLabelText("Quantity").closest("form")!);
    expect(await within(section).findByRole("alert")).toHaveTextContent("Only 2 units are currently available.");
    expect(cartApi.updateCartItemQuantity).not.toHaveBeenCalled();
  });

  it("removes an item and renders the empty cart state", async () => {
    cartApi.getCustomerCarts.mockResolvedValue({ carts: [makeCart("USD")] });
    cartApi.removeCartItem.mockResolvedValue(makeCart("USD", { items: [], subtotal: "0.00", total: "0.00" }));
    renderCart();
    fireEvent.click(await screen.findByRole("button", { name: "Remove" }));
    expect(cartApi.removeCartItem).toHaveBeenCalledWith("USD-item", "buyer-token");
    expect(await screen.findByRole("heading", { name: "Your cart is empty." })).toBeInTheDocument();
  });

  it("shows loading and error states and does not request carts without a customer session", async () => {
    let resolveRequest: ((value: CartCollectionRead) => void) | undefined;
    cartApi.getCustomerCarts.mockImplementationOnce(() => new Promise((resolve) => { resolveRequest = resolve; }));
    const { unmount } = renderCart();
    expect(screen.getByRole("status")).toHaveTextContent("Loading your cart");
    resolveRequest?.({ carts: [] });
    unmount();

    cartApi.getCustomerCarts.mockRejectedValueOnce(new Error("offline"));
    renderCart();
    expect(await screen.findByRole("alert")).toHaveTextContent("Your cart could not be updated");

    cartApi.getCustomerCarts.mockClear();
    renderCart(authValue(null));
    expect(await screen.findByRole("heading", { name: "Your cart is empty." })).toBeInTheDocument();
    expect(cartApi.getCustomerCarts).not.toHaveBeenCalled();
  });
});
