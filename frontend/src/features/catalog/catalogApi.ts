import { apiRequest } from "../../lib/api/client";
import type { CurrencyCode } from "../../lib/format/currency";

export type CatalogCategory = {
  id: string;
  parent_id: string | null;
  name: string;
  slug: string;
  description: string | null;
  sort_order: number;
};

export type CatalogProductImage = {
  id: string;
  image_url: string | null;
  alt_text: string;
  sort_order: number;
  is_primary: boolean;
};

export type CatalogProduct = {
  id: string;
  name: string;
  description: string;
  attributes: Record<string, unknown>;
  unit_price: string;
  currency: CurrencyCode;
  rating_average: string;
  rating_count: number;
  available_quantity: number;
  in_stock: boolean;
  category: { id: string; name: string; slug: string };
  seller_public_name: string;
  created_at: string;
  images: CatalogProductImage[];
};

export type CatalogProductPage = {
  items: CatalogProduct[];
  total: number;
  page: number;
  page_size: number;
};

export type ProductSort = "relevance" | "price_asc" | "price_desc" | "rating" | "newest";

export type ProductSearch = {
  q?: string;
  category_id?: string;
  currency?: CurrencyCode;
  min_price?: string;
  max_price?: string;
  min_rating?: string;
  sort?: ProductSort;
  page?: number;
  page_size?: number;
};

export function getCategories(signal?: AbortSignal): Promise<CatalogCategory[]> {
  return apiRequest<CatalogCategory[]>("/categories", { signal });
}

export function getCategory(categoryId: string, signal?: AbortSignal): Promise<CatalogCategory> {
  return apiRequest<CatalogCategory>(`/categories/${encodeURIComponent(categoryId)}`, { signal });
}

export function getProducts(search: ProductSearch, signal?: AbortSignal): Promise<CatalogProductPage> {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(search)) {
    if (value !== undefined && value !== "") query.set(key, String(value));
  }
  const suffix = query.size > 0 ? `?${query.toString()}` : "";
  return apiRequest<CatalogProductPage>(`/products${suffix}`, { signal });
}

export function getProduct(productId: string, signal?: AbortSignal): Promise<CatalogProduct> {
  return apiRequest<CatalogProduct>(`/products/${encodeURIComponent(productId)}`, { signal });
}

