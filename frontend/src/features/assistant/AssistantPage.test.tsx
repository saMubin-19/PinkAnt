import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { CatalogCategory, CatalogProduct } from "../catalog/catalogApi";

const mocks = vi.hoisted(() => ({
  getCategories: vi.fn(),
  recommendProducts: vi.fn(),
}));

vi.mock("../catalog/catalogApi", () => ({ getCategories: mocks.getCategories }));
vi.mock("./assistantApi", () => ({ recommendProducts: mocks.recommendProducts }));

import { AssistantPage } from "./AssistantPage";

const category: CatalogCategory = {
  id: "4028c3be-9934-4a55-b582-bd4e46c71831",
  parent_id: null,
  name: "Fashion",
  slug: "fashion",
  description: "Everyday clothing and accessories.",
  sort_order: 1,
};

const product: CatalogProduct = {
  id: "d7c43f11-23e2-48b4-a7b6-7a7db9d401ec",
  name: "Linen Shirt",
  description: "A breathable shirt.",
  attributes: { material: "linen" },
  unit_price: "45.00",
  currency: "USD",
  rating_average: "4.50",
  rating_count: 8,
  available_quantity: 4,
  in_stock: true,
  category: { id: category.id, name: category.name, slug: category.slug },
  seller_public_name: "Studio North",
  created_at: "2026-10-01T12:00:00Z",
  images: [],
};

function renderAssistant() {
  return render(<MemoryRouter><AssistantPage /></MemoryRouter>);
}

beforeEach(() => {
  mocks.getCategories.mockReset().mockResolvedValue([category]);
  mocks.recommendProducts.mockReset();
});

describe("Shopping Assistant", () => {
  it("submits budget, currency and selected preferences to the rule-based API", async () => {
    mocks.recommendProducts.mockResolvedValue({
      currency: "USD",
      budget: 65,
      items: [{ product, reasons: ["Within budget.", "Available now: 4 units."] }],
      alternatives: [],
    });
    renderAssistant();

    fireEvent.change(await screen.findByLabelText("Your budget"), { target: { value: "65.00" } });
    fireEvent.change(screen.getByLabelText("Currency"), { target: { value: "USD" } });
    fireEvent.click(screen.getByRole("checkbox", { name: "Fashion" }));
    fireEvent.change(screen.getByLabelText("Minimum rating"), { target: { value: "4" } });
    fireEvent.change(screen.getByLabelText("Prioritize"), { target: { value: "price" } });
    fireEvent.click(screen.getByRole("button", { name: "Find recommendations" }));

    expect(await screen.findByRole("heading", { name: "Recommended for you" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View Linen Shirt" })).toHaveAttribute("href", `/products/${product.id}`);
    expect(screen.getByRole("img", { name: "Linen Shirt image unavailable" })).toHaveClass("product-visual--empty");
    expect(screen.getByText(/Studio North/)).toBeInTheDocument();
    expect(screen.getByText("Within budget.")).toBeInTheDocument();
    expect(mocks.recommendProducts).toHaveBeenCalledWith({
      budget: "65.00",
      currency: "USD",
      category_ids: [category.id],
      min_rating: "4",
      sort_by: "price",
      limit: 8,
    });
  });

  it("shows a clear empty result when the API returns no matches or alternatives", async () => {
    mocks.recommendProducts.mockResolvedValue({ currency: "BDT", budget: "100", items: [], alternatives: [] });
    renderAssistant();
    fireEvent.click(await screen.findByRole("button", { name: "Find recommendations" }));
    expect(await screen.findByText("No available matches for these preferences.")).toBeInTheDocument();
  });

  it("shows backend errors without losing the preference form", async () => {
    mocks.recommendProducts.mockRejectedValue(new Error("offline"));
    renderAssistant();
    fireEvent.click(await screen.findByRole("button", { name: "Find recommendations" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Recommendations could not be loaded");
    expect(screen.getByLabelText("Currency")).toBeInTheDocument();
  });

  it("shows within-budget and above-budget alternatives returned by the API", async () => {
    mocks.recommendProducts.mockResolvedValue({
      currency: "USD",
      budget: "40",
      items: [],
      alternatives: [{ product, within_budget: false, reasons: ["USD 5.00 over budget."] }],
    });
    renderAssistant();
    fireEvent.click(await screen.findByRole("button", { name: "Find recommendations" }));
    expect(await screen.findByText("Above your budget")).toBeInTheDocument();
    expect(screen.getByText("USD 5.00 over budget.")).toBeInTheDocument();
  });
});
