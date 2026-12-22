import { beforeEach, describe, expect, it, vi } from "vitest";
import { getCategories, getProduct, getProducts } from "./catalogApi";

function stubJsonResponse(payload: unknown) {
  const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify(payload), {
    status: 200,
    headers: { "content-type": "application/json" },
  }));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

beforeEach(() => vi.unstubAllGlobals());

describe("catalog API contracts", () => {
  it("uses the existing public category and product routes with supported query fields", async () => {
    const fetchMock = stubJsonResponse([]);
    await getCategories();
    expect(fetchMock.mock.calls[0]?.[0]).toBe("http://127.0.0.1:8000/api/v1/categories");

    fetchMock.mockClear();
    await getProducts({
      q: "linen bag",
      category_id: "category-id",
      currency: "BDT",
      min_price: "100",
      max_price: "500",
      min_rating: "4",
      sort: "price_asc",
      page: 2,
      page_size: 12,
    });
    const requested = new URL(String(fetchMock.mock.calls[0]?.[0]));
    expect(requested.pathname).toBe("/api/v1/products");
    expect(Object.fromEntries(requested.searchParams)).toEqual({
      q: "linen bag",
      category_id: "category-id",
      currency: "BDT",
      min_price: "100",
      max_price: "500",
      min_rating: "4",
      sort: "price_asc",
      page: "2",
      page_size: "12",
    });

    fetchMock.mockClear();
    await getProduct("product-id");
    expect(fetchMock.mock.calls[0]?.[0]).toBe("http://127.0.0.1:8000/api/v1/products/product-id");
  });

});
