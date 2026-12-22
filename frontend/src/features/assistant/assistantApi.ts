import { apiRequest } from "../../lib/api/client";
import type { CatalogProduct } from "../catalog/catalogApi";
import type { CurrencyCode } from "../../lib/format/currency";

export type RecommendationSort = "balanced" | "price" | "rating";

export type RecommendationRequest = {
  budget: string;
  currency: CurrencyCode;
  category_ids: string[];
  min_rating?: string;
  sort_by: RecommendationSort;
  limit: number;
};

export type RecommendedProduct = {
  product: CatalogProduct;
  reasons: string[];
};

export type RecommendedAlternative = RecommendedProduct & {
  within_budget: boolean;
};

export type Recommendations = {
  currency: CurrencyCode;
  budget: string | number;
  items: RecommendedProduct[];
  alternatives: RecommendedAlternative[];
};

export function recommendProducts(request: RecommendationRequest): Promise<Recommendations> {
  return apiRequest<Recommendations>("/assistant/recommendations", {
    method: "POST",
    body: request,
  });
}
