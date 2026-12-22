import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import type { ReactNode } from "react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { AppRoutes } from "../../app/AppRoutes";
import { AuthContext, type AuthContextValue } from "../auth/AuthContext";
import type { UserProfile } from "../auth/authApi";
import { ProductVisual } from "./ProductCard";
import { CategoryPage, HomePage, ProductListingPage } from "./Pages";
import type { CatalogCategory, CatalogProduct, CatalogProductPage } from "./catalogApi";

const catalog = vi.hoisted(() => ({
  getCategories: vi.fn(),
  getCategory: vi.fn(),
  getProduct: vi.fn(),
  getProducts: vi.fn(),
}));

vi.mock("./catalogApi", () => catalog);

const cart = vi.hoisted(() => ({
  addCartItem: vi.fn(),
  getCustomerCarts: vi.fn(),
  CART_UPDATED_EVENT: "pinkant:cart-updated",
}));
vi.mock("../cart/cartApi", () => cart);

const categoryId = "4028c3be-9934-4a55-b582-bd4e46c71831";
const productId = "d7c43f11-23e2-48b4-a7b6-7a7db9d401ec";
const buyer: UserProfile = {
  id: "a11744b5-99b2-4f52-977d-7811bb1af611",
  email: "buyer@example.com",
  display_name: "Buyer",
  phone: null,
  account_status: "active",
  roles: ["customer"],
};
const category: CatalogCategory = {
  id: categoryId,
  parent_id: null,
  name: "Objects",
  slug: "objects",
  description: "Useful objects for everyday life.",
  sort_order: 1,
};

function makeProduct(overrides: Partial<CatalogProduct> = {}): CatalogProduct {
  return {
    id: productId,
    name: "Linen carryall",
    description: "A useful everyday bag.",
    attributes: {},
    unit_price: "42.50",
    currency: "USD",
    rating_average: "4.50",
    rating_count: 2,
    available_quantity: 5,
    in_stock: true,
    category: { id: categoryId, name: "Objects", slug: "objects" },
    seller_public_name: "Studio North",
    created_at: "2026-10-01T12:00:00Z",
    images: [
      { id: "image-one", image_url: "https://assets.example/item-front.jpg", alt_text: "Front view of the carryall", sort_order: 0, is_primary: true },
      { id: "image-two", image_url: "https://assets.example/item-side.jpg", alt_text: "Side view of the carryall", sort_order: 1, is_primary: false },
    ],
    ...overrides,
  };
}

function makePage(items: CatalogProduct[] = [makeProduct()], overrides: Partial<CatalogProductPage> = {}): CatalogProductPage {
  return { items, total: items.length, page: 1, page_size: 12, ...overrides };
}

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

function renderApp(path: string, user: UserProfile | null = null) {
  return render(
    <AuthContext.Provider value={authValue(user)}>
      <MemoryRouter initialEntries={[path]}><AppRoutes /></MemoryRouter>
    </AuthContext.Provider>,
  );
}

function renderPage(page: ReactNode, path = "/") {
  return render(<MemoryRouter initialEntries={[path]}>{page}</MemoryRouter>);
}

beforeEach(() => {
  catalog.getCategories.mockReset().mockResolvedValue([category]);
  catalog.getCategory.mockReset().mockResolvedValue(category);
  catalog.getProduct.mockReset().mockResolvedValue(makeProduct());
  catalog.getProducts.mockReset().mockResolvedValue(makePage());
  cart.addCartItem.mockReset().mockResolvedValue({});
  cart.getCustomerCarts.mockReset().mockResolvedValue({ carts: [] });
});

describe("customer marketplace homepage", () => {
  it("renders live categories and recently added products", async () => {
    renderPage(<HomePage />);
    expect(screen.getByRole("heading", { name: "Find the things that feel like you." })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: /Objects/ })).toHaveAttribute("href", `/categories/${categoryId}`);
    expect(await screen.findByRole("heading", { name: "Linen carryall" })).toBeInTheDocument();
    expect(catalog.getProducts).toHaveBeenCalledWith({ sort: "newest", page: 1, page_size: 8 }, expect.any(AbortSignal));
  });

  it("shows useful empty states when no categories or products are returned", async () => {
    catalog.getCategories.mockResolvedValue([]);
    catalog.getProducts.mockResolvedValue(makePage([], { total: 0 }));
    renderPage(<HomePage />);
    expect(await screen.findByText("Categories will appear here when they are available.")).toBeInTheDocument();
    expect(await screen.findByText("There are no products to show yet.")).toBeInTheDocument();
  });

  it("reports category and product API failures", async () => {
    catalog.getCategories.mockRejectedValue(new Error("offline"));
    catalog.getProducts.mockRejectedValue(new Error("offline"));
    renderPage(<HomePage />);
    expect(await screen.findByText(/Categories are unavailable right now/)).toBeInTheDocument();
    expect(await screen.findByText(/Products are unavailable right now/)).toBeInTheDocument();
  });
});

describe("catalog discovery", () => {
  it("preserves URL filters, currency, sorting and pagination in backend requests", async () => {
    catalog.getProducts.mockResolvedValue(makePage([makeProduct()], { total: 25, page: 1 }));
    renderPage(<ProductListingPage />, `/products?q=linen&category_id=${categoryId}&currency=BDT&min_price=10&sort=price_asc`);
    await screen.findByRole("heading", { name: "Results for “linen”" });
    await waitFor(() => expect(catalog.getProducts).toHaveBeenCalledWith({
      q: "linen",
      category_id: categoryId,
      currency: "BDT",
      min_price: "10",
      max_price: undefined,
      min_rating: undefined,
      sort: "price_asc",
      page: 1,
      page_size: 12,
    }, expect.any(AbortSignal)));
    fireEvent.change(screen.getByLabelText("Minimum rating"), { target: { value: "4.5" } });
    await waitFor(() => expect(catalog.getProducts).toHaveBeenLastCalledWith(expect.objectContaining({ min_rating: "4.5", page: 1 }), expect.any(AbortSignal)));
    fireEvent.change(screen.getByLabelText("Sort by"), { target: { value: "rating" } });
    await waitFor(() => expect(catalog.getProducts).toHaveBeenLastCalledWith(expect.objectContaining({ sort: "rating", min_rating: "4.5", page: 1 }), expect.any(AbortSignal)));
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => expect(catalog.getProducts).toHaveBeenLastCalledWith(expect.objectContaining({ sort: "rating", min_rating: "4.5", page: 2 }), expect.any(AbortSignal)));
  });

  it("debounces keyword searches and passes the keyword to the backend", async () => {
    renderPage(<ProductListingPage />, "/products");
    fireEvent.change(screen.getByLabelText("Search"), { target: { value: "canvas bag" } });
    await waitFor(() => expect(catalog.getProducts).toHaveBeenLastCalledWith(expect.objectContaining({ q: "canvas bag" }), expect.any(AbortSignal)), { timeout: 1500 });
  });

  it("requires a selected currency before applying a price range", async () => {
    renderPage(<ProductListingPage />, "/products");
    const minInput = screen.getByLabelText("Minimum");
    fireEvent.change(minInput, { target: { value: "25" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply price filters" }));
    expect(await screen.findByText(/Choose BDT or USD before applying a price range/)).toBeInTheDocument();
    expect(catalog.getProducts).not.toHaveBeenCalledWith(expect.objectContaining({ min_price: "25" }), expect.anything());

    fireEvent.change(screen.getByLabelText("Currency"), { target: { value: "BDT" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply price filters" }));
    await waitFor(() => expect(catalog.getProducts).toHaveBeenLastCalledWith(expect.objectContaining({ currency: "BDT", min_price: "25" }), expect.any(AbortSignal)));
  });

  it("ignores URL price ranges that do not identify a currency", async () => {
    renderPage(<ProductListingPage />, "/products?min_price=10&max_price=20");
    expect(await screen.findByText(/Choose BDT or USD before applying a price range/)).toBeInTheDocument();
    await waitFor(() => expect(catalog.getProducts).toHaveBeenCalled());
    expect(catalog.getProducts).toHaveBeenLastCalledWith(expect.objectContaining({ currency: undefined, min_price: undefined, max_price: undefined }), expect.any(AbortSignal));
  });

  it("shows empty results and a reset action", async () => {
    catalog.getProducts.mockResolvedValue(makePage([], { total: 0 }));
    renderPage(<ProductListingPage />, `/products?category_id=${categoryId}`);
    expect(await screen.findByRole("heading", { name: "No products match those filters." })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    await waitFor(() => expect(catalog.getProducts).toHaveBeenLastCalledWith(expect.objectContaining({ category_id: undefined, page: 1 }), expect.any(AbortSignal)));
  });

  it("reports a product-list API failure", async () => {
    catalog.getProducts.mockRejectedValue(new Error("offline"));
    renderPage(<ProductListingPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Products could not be loaded");
  });

  it("handles invalid and unavailable category identifiers", async () => {
    render(
      <MemoryRouter initialEntries={["/categories/not-a-uuid"]}>
        <Routes><Route path="/categories/:categoryId" element={<CategoryPage />} /></Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByRole("heading", { name: "Category not found" })).toBeInTheDocument();
    expect(catalog.getCategory).not.toHaveBeenCalled();
  });
});

describe("product details and cart action", () => {
  it("loads product details and changes the selected image", async () => {
    renderApp(`/products/${productId}`);
    expect(await screen.findByRole("heading", { name: "Linen carryall" })).toBeInTheDocument();
    expect(screen.getByText(/USD.*42\.50/)).toBeInTheDocument();
    expect(screen.getAllByAltText("Front view of the carryall")).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: "Show image 2: Side view of the carryall" }));
    expect(screen.getAllByAltText("Side view of the carryall")).toHaveLength(2);
  });

  it("handles invalid product IDs without making a request", async () => {
    renderApp("/products/not-a-product-id");
    expect(await screen.findByRole("heading", { name: "Product not found" })).toBeInTheDocument();
    expect(catalog.getProduct).not.toHaveBeenCalled();
  });

  it("adds the selected quantity for an authenticated customer using the server product ID", async () => {
    renderApp(`/products/${productId}`, buyer);
    await screen.findByRole("heading", { name: "Linen carryall" });
    fireEvent.change(screen.getByLabelText("Quantity"), { target: { value: "3" } });
    fireEvent.click(screen.getByRole("button", { name: "Add to cart" }));
    expect(await screen.findByText("Added 3 items to your USD cart.")).toBeInTheDocument();
    expect(cart.addCartItem).toHaveBeenCalledWith(productId, 3, "test-session-token");
  });

  it("directs anonymous customers to login and preserves the product return route", async () => {
    renderApp(`/products/${productId}`);
    await screen.findByRole("heading", { name: "Linen carryall" });
    fireEvent.click(screen.getByRole("button", { name: "Add to cart" }));
    expect(await screen.findByRole("heading", { name: "Good to see you." })).toBeInTheDocument();
    expect(cart.addCartItem).not.toHaveBeenCalled();
  });

  it("does not allow a seller-only account to use the customer cart action", async () => {
    renderApp(`/products/${productId}`, { ...buyer, roles: ["seller"] });
    await screen.findByRole("heading", { name: "Linen carryall" });
    fireEvent.click(screen.getByRole("button", { name: "Add to cart" }));
    expect(await screen.findByText("A customer account is required to add products to a cart.")).toBeInTheDocument();
    expect(cart.addCartItem).not.toHaveBeenCalled();
  });

  it("prevents quantity beyond stock and out-of-stock products from being added", async () => {
    renderApp(`/products/${productId}`, buyer);
    await screen.findByRole("heading", { name: "Linen carryall" });
    fireEvent.change(screen.getByLabelText("Quantity"), { target: { value: "6" } });
    fireEvent.submit(screen.getByLabelText("Quantity").closest("form")!);
    expect(await screen.findByText("Choose a quantity within the available stock.")).toBeInTheDocument();
    expect(cart.addCartItem).not.toHaveBeenCalled();

    catalog.getProduct.mockResolvedValueOnce(makeProduct({ in_stock: false, available_quantity: 0, images: [] }));
    renderApp(`/products/${productId}`, buyer);
    expect(await screen.findByRole("button", { name: "Unavailable" })).toBeDisabled();
  });
});

describe("product image fallback", () => {
  it("shows the branded fallback when the API has no image metadata", () => {
    render(<ProductVisual productName="Minimalist Linen Shirt" />);

    expect(screen.getByRole("img", { name: "Minimalist Linen Shirt image unavailable" })).toHaveClass(
      "product-visual--empty",
    );
    expect(screen.getByText("Minimalist Linen Shirt")).toBeInTheDocument();
  });

  it("shows the branded fallback when a static image cannot load", () => {
    render(
      <ProductVisual
        image={{
          id: "missing-image",
          image_url: "/products/fashion/minimalist-linen-shirt.webp",
          alt_text: "Minimalist Linen Shirt",
          sort_order: 0,
          is_primary: true,
        }}
        productName="Minimalist Linen Shirt"
      />,
    );

    fireEvent.error(screen.getByRole("img", { name: "Minimalist Linen Shirt" }));
    expect(screen.getByRole("img", { name: "Minimalist Linen Shirt image unavailable" })).toHaveClass(
      "product-visual--empty",
    );
  });
});
