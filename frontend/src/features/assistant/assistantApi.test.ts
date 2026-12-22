import { beforeEach, describe, expect, it, vi } from "vitest";

const apiRequest = vi.hoisted(() => vi.fn());
vi.mock("../../lib/api/client", () => ({ apiRequest }));

import { recommendProducts } from "./assistantApi";

describe("assistantApi", () => {
  beforeEach(() => apiRequest.mockReset());

  it("posts preferences to the existing recommendations endpoint", async () => {
    apiRequest.mockResolvedValue({ currency: "BDT", budget: 5000, items: [], alternatives: [] });
    const request = {
      budget: "5000.00",
      currency: "BDT" as const,
      category_ids: ["4028c3be-9934-4a55-b582-bd4e46c71831"],
      min_rating: "4",
      sort_by: "rating" as const,
      limit: 8,
    };

    await expect(recommendProducts(request)).resolves.toEqual({
      currency: "BDT",
      budget: 5000,
      items: [],
      alternatives: [],
    });
    expect(apiRequest).toHaveBeenCalledWith("/assistant/recommendations", {
      method: "POST",
      body: request,
    });
  });
});
