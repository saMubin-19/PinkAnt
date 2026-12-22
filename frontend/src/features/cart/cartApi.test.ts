import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  addCartItem,
  CART_UPDATED_EVENT,
  getCustomerCarts,
  removeCartItem,
  updateCartItemQuantity,
} from "./cartApi";

function stubJsonResponse(payload: unknown) {
  const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify(payload), {
    status: 200,
    headers: { "content-type": "application/json" },
  }));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

beforeEach(() => vi.unstubAllGlobals());

describe("customer cart API", () => {
  it("retrieves only the authenticated customer's currency-separated carts", async () => {
    const fetchMock = stubJsonResponse({ carts: [] });
    await getCustomerCarts("buyer-token");
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/api/v1/cart");
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer buyer-token");
  });

  it("adds only a product ID and quantity, then notifies the shared cart count", async () => {
    const fetchMock = stubJsonResponse({ id: "cart", currency: "BDT", items: [], subtotal: "0", total: "0" });
    const eventListener = vi.fn();
    window.addEventListener(CART_UPDATED_EVENT, eventListener);
    await addCartItem("product-id", 3, "buyer-token");

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/api/v1/cart/items");
    expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual({ product_id: "product-id", quantity: 3 });
    expect(JSON.parse(String(init.body))).not.toHaveProperty("unit_price");
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer buyer-token");
    expect(eventListener).toHaveBeenCalledTimes(1);
    window.removeEventListener(CART_UPDATED_EVENT, eventListener);
  });

  it("uses the existing quantity and remove endpoints", async () => {
    const fetchMock = stubJsonResponse({ id: "cart", currency: "USD", items: [], subtotal: "0", total: "0" });
    await updateCartItemQuantity("item-id", 4, "buyer-token");
    let [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/api/v1/cart/items/item-id");
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(String(init.body))).toEqual({ quantity: 4 });

    fetchMock.mockClear();
    await removeCartItem("item-id", "buyer-token");
    [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/api/v1/cart/items/item-id");
    expect(init.method).toBe("DELETE");
    expect(init.body).toBeUndefined();
  });
});
