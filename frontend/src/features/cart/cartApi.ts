import { apiRequest } from "../../lib/api/client";
import type { CurrencyCode } from "../../lib/format/currency";
import type { CatalogProductImage } from "../catalog/catalogApi";

export type CartItemRead = {
  id: string;
  product_id: string;
  product_name: string;
  sku: string;
  seller_public_name: string;
  images: CatalogProductImage[];
  currency: CurrencyCode;
  quantity: number;
  unit_price: string;
  line_total: string;
  available_quantity: number;
  is_available: boolean;
};

export type CartRead = {
  id: string;
  currency: CurrencyCode;
  items: CartItemRead[];
  subtotal: string;
  total: string;
  updated_at: string;
};

export type CartCollectionRead = { carts: CartRead[] };

export const CART_UPDATED_EVENT = "pinkant:cart-updated";

function notifyCartUpdated(): void {
  if (typeof window !== "undefined") window.dispatchEvent(new Event(CART_UPDATED_EVENT));
}

export function getCustomerCarts(token: string, signal?: AbortSignal): Promise<CartCollectionRead> {
  return apiRequest<CartCollectionRead>("/cart", { token, signal });
}

export async function addCartItem(
  productId: string,
  quantity: number,
  token: string,
  signal?: AbortSignal,
): Promise<CartRead> {
  const cart = await apiRequest<CartRead>("/cart/items", {
    method: "POST",
    body: { product_id: productId, quantity },
    token,
    signal,
  });
  notifyCartUpdated();
  return cart;
}

export async function updateCartItemQuantity(
  itemId: string,
  quantity: number,
  token: string,
  signal?: AbortSignal,
): Promise<CartRead> {
  const cart = await apiRequest<CartRead>(`/cart/items/${encodeURIComponent(itemId)}`, {
    method: "PATCH",
    body: { quantity },
    token,
    signal,
  });
  notifyCartUpdated();
  return cart;
}

export async function removeCartItem(itemId: string, token: string, signal?: AbortSignal): Promise<CartRead> {
  const cart = await apiRequest<CartRead>(`/cart/items/${encodeURIComponent(itemId)}`, {
    method: "DELETE",
    token,
    signal,
  });
  notifyCartUpdated();
  return cart;
}
