import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router";
import { FeedbackMessage } from "../../components/ui/FeedbackMessage";
import { ApiError } from "../../lib/api/client";
import { formatMoney } from "../../lib/format/currency";
import { useAuth } from "../auth/AuthContext";
import { addCartItem } from "../cart/cartApi";
import {
  getCategories,
  getCategory,
  getProduct,
  getProducts,
  type CatalogCategory,
  type CatalogProduct,
  type CatalogProductPage,
  type ProductSearch,
  type ProductSort,
} from "./catalogApi";
import { ProductCard, ProductVisual, primaryProductImage } from "./ProductCard";

const PAGE_SIZE = 12;
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

function validId(value: string | undefined): value is string {
  return Boolean(value && UUID_PATTERN.test(value));
}

function parseNumber(value: string | null): number | undefined {
  if (value === null || value.trim() === "") return undefined;
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : undefined;
}

function searchFromParams(params: URLSearchParams, forcedCategoryId?: string): ProductSearch {
  const rawSort = params.get("sort");
  const sort: ProductSort = rawSort === "relevance" || rawSort === "price_asc" || rawSort === "price_desc" || rawSort === "rating" || rawSort === "newest"
    ? rawSort
    : "newest";
  const currency = params.get("currency");
  const selectedCurrency = currency === "BDT" || currency === "USD" ? currency : undefined;
  const priceRangeHasCurrency = Boolean(selectedCurrency);
  const page = Number(params.get("page"));
  const minRating = parseNumber(params.get("min_rating"));
  return {
    q: params.get("q")?.trim() || undefined,
    category_id: forcedCategoryId ?? params.get("category_id") ?? undefined,
    currency: selectedCurrency,
    min_price: priceRangeHasCurrency ? parseNumber(params.get("min_price"))?.toString() : undefined,
    max_price: priceRangeHasCurrency ? parseNumber(params.get("max_price"))?.toString() : undefined,
    min_rating: minRating !== undefined && minRating <= 5 ? minRating.toString() : undefined,
    sort,
    page: Number.isInteger(page) && page >= 1 ? page : 1,
    page_size: PAGE_SIZE,
  };
}

function categoryHref(category: CatalogCategory): string {
  return `/categories/${category.id}`;
}

export function HomePage() {
  const [categories, setCategories] = useState<CatalogCategory[]>([]);
  const [products, setProducts] = useState<CatalogProduct[]>([]);
  const [categoryState, setCategoryState] = useState<"loading" | "ready" | "error">("loading");
  const [productState, setProductState] = useState<"loading" | "ready" | "error">("loading");

  useEffect(() => {
    const controller = new AbortController();
    void getCategories(controller.signal)
      .then((result) => {
        setCategories(result);
        setCategoryState("ready");
      })
      .catch(() => {
        if (!controller.signal.aborted) setCategoryState("error");
      });
    void getProducts({ sort: "newest", page: 1, page_size: 8 }, controller.signal)
      .then((result) => {
        setProducts(result.items);
        setProductState("ready");
      })
      .catch(() => {
        if (!controller.signal.aborted) setProductState("error");
      });
    return () => controller.abort();
  }, []);

  const leadProduct = products[0];

  return (
    <div className="market-home">
      <section className="market-hero">
        <div className="market-hero__inner content-width">
          <div className="market-hero__copy">
            <p className="eyebrow">A more considered marketplace</p>
            <h1 className="display-heading">Find the things that feel like you.</h1>
            <p className="market-hero__dek">Discover thoughtful finds from independent sellers, with the details and prices you need to choose well.</p>
            <div className="market-hero__actions">
              <Link className="button-primary" to="/products">Explore the marketplace <span aria-hidden="true">↗</span></Link>
              <Link className="market-hero__text-link" to="#shop-by-category">Browse categories</Link>
            </div>
            <p className="market-hero__currency-note">Prices stay in their original currency: BDT or USD.</p>
          </div>
          <div className="market-hero__visual" aria-label={leadProduct ? `A product from the marketplace: ${leadProduct.name}` : "PinkAnt marketplace introduction"}>
            {leadProduct ? (
              <>
                <Link className="market-hero__image-link" to={`/products/${leadProduct.id}`} aria-label={`Discover ${leadProduct.name}`}>
                  <ProductVisual image={primaryProductImage(leadProduct)} productName={leadProduct.name} />
                </Link>
                <div className="market-hero__caption">
                  <span className="eyebrow">Recently added</span>
                  <Link to={`/products/${leadProduct.id}`}>{leadProduct.name}</Link>
                  <span>{formatMoney(leadProduct.unit_price, leadProduct.currency)}</span>
                </div>
              </>
            ) : (
              <div className="market-hero__editorial" aria-hidden="true">
                <span className="market-hero__editorial-mark">PA</span>
                <span className="market-hero__editorial-rule" />
                <span className="market-hero__editorial-label">An open place for good finds</span>
              </div>
            )}
          </div>
        </div>
      </section>

      <section className="market-section content-width" id="shop-by-category" aria-labelledby="home-categories-heading">
        <div className="market-section__heading">
          <div>
            <p className="eyebrow">Start somewhere</p>
            <h2 id="home-categories-heading">Browse by category</h2>
          </div>
          <Link className="text-link" to="/products">View the full marketplace <span aria-hidden="true">→</span></Link>
        </div>
        {categoryState === "loading" && <p className="market-loading" role="status">Loading categories…</p>}
        {categoryState === "error" && <FeedbackMessage tone="error">Categories are unavailable right now. Please try again shortly.</FeedbackMessage>}
        {categoryState === "ready" && categories.length === 0 && <p className="market-empty-inline">Categories will appear here when they are available.</p>}
        {categories.length > 0 && (
          <div className="category-list">
            {categories.map((category, index) => (
              <Link className="category-link" to={categoryHref(category)} key={category.id}>
                <span className="category-link__index" aria-hidden="true">{String(index + 1).padStart(2, "0")}</span>
                <span className="category-link__name">{category.name}</span>
                <span className="category-link__arrow" aria-hidden="true">↗</span>
                {category.description && <span className="category-link__description">{category.description}</span>}
              </Link>
            ))}
          </div>
        )}
      </section>

      <section className="market-section market-section--products" aria-labelledby="home-products-heading">
        <div className="content-width">
          <div className="market-section__heading">
            <div>
              <p className="eyebrow">A fresh look</p>
              <h2 id="home-products-heading">Recently added</h2>
            </div>
            <Link className="text-link" to="/products?sort=newest">See all products <span aria-hidden="true">→</span></Link>
          </div>
          {productState === "loading" && <p className="market-loading" role="status">Loading the latest products…</p>}
          {productState === "error" && <FeedbackMessage tone="error">Products are unavailable right now. Please try again shortly.</FeedbackMessage>}
          {productState === "ready" && products.length === 0 && <p className="market-empty-inline">There are no products to show yet.</p>}
          {products.length > 0 && <div className="product-grid product-grid--home">{products.map((product, index) => <ProductCard key={product.id} product={product} index={index} />)}</div>}
        </div>
      </section>

      <section className="market-note-band">
        <div className="content-width market-note-band__inner">
          <span className="market-note-band__mark" aria-hidden="true">01</span>
          <p>Good choices start with clear details.</p>
          <Link className="text-link" to="/products">Make your next discovery <span aria-hidden="true">↗</span></Link>
        </div>
      </section>
    </div>
  );
}

export function ProductListingPage() {
  return <CatalogBrowser eyebrow="The PinkAnt marketplace" title="Discover products" />;
}

export function CategoryPage() {
  const { categoryId } = useParams();
  const [category, setCategory] = useState<CatalogCategory | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");

  useEffect(() => {
    if (!validId(categoryId)) {
      setStatus("error");
      return;
    }
    const controller = new AbortController();
    setStatus("loading");
    void getCategory(categoryId, controller.signal)
      .then((result) => {
        if (controller.signal.aborted) return;
        setCategory(result);
        setStatus("ready");
      })
      .catch(() => {
        if (!controller.signal.aborted) setStatus("error");
      });
    return () => controller.abort();
  }, [categoryId]);

  if (status === "loading") return <section className="catalog-page content-width"><p className="market-loading" role="status">Loading category…</p></section>;
  if (status === "error" || !category) {
    return <CatalogMessage title="Category not found" copy="This category is unavailable or no longer active." action={<Link className="button-secondary" to="/products">Browse all products</Link>} />;
  }
  return <CatalogBrowser eyebrow="Explore by category" title={category.name} description={category.description ?? undefined} forcedCategoryId={category.id} />;
}

function CatalogBrowser({
  eyebrow,
  title,
  description,
  forcedCategoryId,
}: {
  eyebrow: string;
  title: string;
  description?: string;
  forcedCategoryId?: string;
}) {
  const [params, setParams] = useSearchParams();
  const [categories, setCategories] = useState<CatalogCategory[]>([]);
  const [categoryError, setCategoryError] = useState(false);
  const [result, setResult] = useState<CatalogProductPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const queryKey = params.toString();
  const query = searchFromParams(new URLSearchParams(queryKey), forcedCategoryId);
  const queryText = params.get("q") ?? "";
  const minPriceParam = params.get("min_price") ?? "";
  const maxPriceParam = params.get("max_price") ?? "";
  const [searchDraft, setSearchDraft] = useState(query.q ?? "");
  const [minPriceDraft, setMinPriceDraft] = useState(minPriceParam);
  const [maxPriceDraft, setMaxPriceDraft] = useState(maxPriceParam);
  const [filterError, setFilterError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    void getCategories(controller.signal)
      .then(setCategories)
      .catch(() => {
        if (!controller.signal.aborted) setCategoryError(true);
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    setSearchDraft(queryText);
  }, [queryText]);

  useEffect(() => setMinPriceDraft(minPriceParam), [minPriceParam]);
  useEffect(() => setMaxPriceDraft(maxPriceParam), [maxPriceParam]);

  useEffect(() => {
    const timeout = window.setTimeout(() => {
      const current = new URLSearchParams(queryKey);
      const normalized = searchDraft.trim();
      if ((current.get("q") ?? "") === normalized) return;
      if (normalized) current.set("q", normalized);
      else current.delete("q");
      current.delete("page");
      setParams(current);
    }, 350);
    return () => window.clearTimeout(timeout);
  }, [searchDraft, queryKey, setParams]);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    void getProducts(query, controller.signal)
      .then((nextResult) => {
        if (!controller.signal.aborted) setResult(nextResult);
      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) setError(reason instanceof ApiError ? reason.message : "Products could not be loaded. Please try again.");
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [queryKey, forcedCategoryId]);

  function updateParams(changes: Record<string, string | null>, resetPage = true) {
    const next = new URLSearchParams(params);
    Object.entries(changes).forEach(([key, value]) => {
      if (value === null || value === "") next.delete(key);
      else next.set(key, value);
    });
    if (resetPage) next.delete("page");
    setParams(next);
  }

  function applyFilters(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFilterError(null);
    const min = minPriceDraft.trim();
    const max = maxPriceDraft.trim();
    const currency = params.get("currency");
    if ((min || max) && currency !== "BDT" && currency !== "USD") {
      setFilterError("Choose BDT or USD before applying a price range. Prices are never converted.");
      return;
    }
    const minValue = min ? Number(min) : undefined;
    const maxValue = max ? Number(max) : undefined;
    if ((min && (!Number.isFinite(minValue) || (minValue ?? -1) < 0)) || (max && (!Number.isFinite(maxValue) || (maxValue ?? -1) < 0))) {
      setFilterError("Enter a valid non-negative price.");
      return;
    }
    if (minValue !== undefined && maxValue !== undefined && minValue > maxValue) {
      setFilterError("The minimum price must not exceed the maximum price.");
      return;
    }
    updateParams({
      q: searchDraft.trim() || null,
      min_price: min || null,
      max_price: max || null,
      min_rating: params.get("min_rating"),
    });
  }

  function clearFilters() {
    setFilterError(null);
    setSearchDraft("");
    setMinPriceDraft("");
    setMaxPriceDraft("");
    setParams(new URLSearchParams());
  }

  function changePage(page: number) {
    updateParams({ page: page > 1 ? String(page) : null }, false);
  }

  const totalPages = result ? Math.max(1, Math.ceil(result.total / result.page_size)) : 1;
  const activePage = query.page ?? 1;
  const hasFilters = Boolean(query.q || params.get("category_id") || params.get("currency") || params.get("min_price") || params.get("max_price") || params.get("min_rating"));
  const priceCurrencyMissing = Boolean((params.get("min_price") || params.get("max_price")) && query.currency === undefined);

  return (
    <section className="catalog-page content-width">
      <header className="catalog-heading">
        <div>
          <p className="eyebrow">{eyebrow}</p>
          <h1 className="page-heading">{query.q ? `Results for “${query.q}”` : title}</h1>
          {description && <p className="body-copy">{description}</p>}
        </div>
        <p className="catalog-heading__currency">A product’s price is shown in its listed currency.</p>
      </header>

      <div className="catalog-layout">
        <aside className="catalog-filter-panel" aria-label="Product filters">
          <div className="catalog-filter-panel__top">
            <p className="eyebrow">Refine your search</p>
            <button className="catalog-clear" type="button" onClick={clearFilters}>Clear all</button>
          </div>
          <form className="catalog-filters" onSubmit={applyFilters}>
            <label className="field-label" htmlFor="catalog-search">Search
              <input className="field-control" id="catalog-search" type="search" value={searchDraft} onChange={(event) => setSearchDraft(event.target.value)} placeholder="Name or keyword" />
            </label>
            {!forcedCategoryId && (
              <label className="field-label" htmlFor="catalog-category">Category
                <select className="field-control" id="catalog-category" value={params.get("category_id") ?? ""} onChange={(event) => updateParams({ category_id: event.target.value || null })}>
                  <option value="">All categories</option>
                  {categories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}
                </select>
                {categoryError && <span className="catalog-field-note">Category options could not be loaded.</span>}
              </label>
            )}
            <label className="field-label" htmlFor="catalog-currency">Currency
              <select className="field-control" id="catalog-currency" value={params.get("currency") ?? ""} onChange={(event) => updateParams({ currency: event.target.value || null })}>
                <option value="">All currencies (prices stay separate)</option>
                <option value="BDT">BDT</option>
                <option value="USD">USD</option>
              </select>
            </label>
            <fieldset className="catalog-price-fields">
              <legend>Price range</legend>
              <div className="catalog-price-fields__row">
                <label className="field-label" htmlFor="catalog-min-price">Minimum
                  <input className="field-control" id="catalog-min-price" inputMode="decimal" type="number" min="0" step="0.01" value={minPriceDraft} onChange={(event) => setMinPriceDraft(event.target.value)} />
                </label>
                <label className="field-label" htmlFor="catalog-max-price">Maximum
                  <input className="field-control" id="catalog-max-price" inputMode="decimal" type="number" min="0" step="0.01" value={maxPriceDraft} onChange={(event) => setMaxPriceDraft(event.target.value)} />
                </label>
              </div>
              <span className="catalog-field-note">Choose a currency to filter by price.</span>
            </fieldset>
            <label className="field-label" htmlFor="catalog-rating">Minimum rating
              <select className="field-control" id="catalog-rating" value={params.get("min_rating") ?? ""} onChange={(event) => updateParams({ min_rating: event.target.value || null })}>
                <option value="">Any rating</option>
                <option value="3">3 and above</option>
                <option value="4">4 and above</option>
                <option value="4.5">4.5 and above</option>
              </select>
            </label>
            {filterError && <FeedbackMessage tone="error">{filterError}</FeedbackMessage>}
            {priceCurrencyMissing && !filterError && <FeedbackMessage tone="error">Choose BDT or USD before applying a price range. Prices are never converted.</FeedbackMessage>}
            <button className="button-secondary catalog-apply" type="submit">Apply price filters</button>
          </form>
        </aside>

        <div className="catalog-results">
          <div className="catalog-results__bar">
            <p aria-live="polite">{loading && !result ? "Loading products…" : result ? `${result.total} ${result.total === 1 ? "product" : "products"}` : "Product results"}</p>
            <label className="catalog-sort" htmlFor="catalog-sort">Sort by
              <select id="catalog-sort" className="field-control" value={params.get("sort") ?? "newest"} onChange={(event) => updateParams({ sort: event.target.value as ProductSort })}>
                <option value="newest">Recently added</option>
                <option value="relevance">Relevance</option>
                <option value="price_asc">Price: low to high</option>
                <option value="price_desc">Price: high to low</option>
                <option value="rating">Rating</option>
              </select>
            </label>
          </div>
          {error && <FeedbackMessage tone="error">{error}</FeedbackMessage>}
          {loading && !result && <div className="catalog-loading" role="status">Loading products…</div>}
          {result && result.items.length > 0 && <div className="product-grid">{result.items.map((product, index) => <ProductCard key={product.id} product={product} index={index} />)}</div>}
          {result && result.items.length === 0 && (
            <div className="catalog-empty">
              <span className="eyebrow">Nothing here just yet</span>
              <h2>No products match those filters.</h2>
              <p>Try a different search, category, currency or price range.</p>
              <button className="button-secondary" type="button" onClick={clearFilters}>Clear filters</button>
            </div>
          )}
          {result && result.items.length > 0 && totalPages > 1 && (
            <nav className="catalog-pagination" aria-label="Product pages">
              <button type="button" className="button-secondary" onClick={() => changePage(activePage - 1)} disabled={activePage <= 1}>Previous</button>
              <span>Page {activePage} of {totalPages}</span>
              <button type="button" className="button-secondary" onClick={() => changePage(activePage + 1)} disabled={activePage >= totalPages}>Next</button>
            </nav>
          )}
          {loading && result && <p className="catalog-refresh" role="status">Updating results…</p>}
          {!loading && !result && !error && hasFilters && <p className="catalog-empty-inline">No product response was returned.</p>}
        </div>
      </div>
    </section>
  );
}

export function ProductDetailPage() {
  const { productId } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const { user, accessToken } = useAuth();
  const [product, setProduct] = useState<CatalogProduct | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [selectedImage, setSelectedImage] = useState(0);
  const [quantity, setQuantity] = useState(1);
  const [pending, setPending] = useState(false);
  const [feedback, setFeedback] = useState<{ tone: "error" | "info"; text: string } | null>(null);

  useEffect(() => {
    if (!validId(productId)) {
      setStatus("error");
      return;
    }
    const controller = new AbortController();
    setStatus("loading");
    setProduct(null);
    setSelectedImage(0);
    setQuantity(1);
    void getProduct(productId, controller.signal)
      .then((result) => {
        if (controller.signal.aborted) return;
        setProduct(result);
        setStatus("ready");
      })
      .catch(() => {
        if (!controller.signal.aborted) setStatus("error");
      });
    return () => controller.abort();
  }, [productId]);

  const images = product ? [...product.images].filter((image) => Boolean(image.image_url)).sort((left, right) => Number(right.is_primary) - Number(left.is_primary) || left.sort_order - right.sort_order) : [];
  const selected = images[selectedImage];

  async function addToCart(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!product) return;
    setFeedback(null);
    if (!user) {
      navigate("/login", { state: { from: `${location.pathname}${location.search}` } });
      return;
    }
    if (!user.roles.includes("customer")) {
      setFeedback({ tone: "error", text: "A customer account is required to add products to a cart." });
      return;
    }
    if (!Number.isInteger(quantity) || quantity < 1 || quantity > product.available_quantity || !product.in_stock) {
      setFeedback({ tone: "error", text: "Choose a quantity within the available stock." });
      return;
    }
    if (!accessToken) {
      setFeedback({ tone: "error", text: "Please sign in again before adding this item." });
      return;
    }
    setPending(true);
    try {
      await addCartItem(product.id, quantity, accessToken);
      setFeedback({ tone: "info", text: `Added ${quantity} ${quantity === 1 ? "item" : "items"} to your ${product.currency} cart.` });
    } catch (reason) {
      setFeedback({ tone: "error", text: reason instanceof ApiError ? reason.message : "This item could not be added. Please try again." });
    } finally {
      setPending(false);
    }
  }

  if (status === "loading") return <section className="product-detail-page content-width"><p className="market-loading" role="status">Loading product…</p></section>;
  if (status === "error" || !product) {
    return <CatalogMessage title="Product not found" copy="This product is unavailable or no longer listed." action={<Link className="button-secondary" to="/products">Back to the marketplace</Link>} />;
  }

  const available = product.in_stock && product.available_quantity > 0;
  return (
    <article className="product-detail-page content-width">
      <nav className="product-breadcrumb" aria-label="Breadcrumb">
        <Link to="/products">Marketplace</Link><span aria-hidden="true">/</span><Link to={`/categories/${product.category.id}`}>{product.category.name}</Link>
      </nav>
      <div className="product-detail-layout">
        <section className="product-gallery" aria-label={`${product.name} images`}>
          <div className="product-gallery__main">
            <ProductVisual image={selected} productName={product.name} />
            {images.length > 1 && <span className="product-gallery__count">{selectedImage + 1} / {images.length}</span>}
          </div>
          {images.length > 1 && (
            <div className="product-gallery__thumbs" role="group" aria-label="Choose product image">
              {images.map((image, index) => (
                <button
                  className={`product-gallery__thumb${index === selectedImage ? " is-selected" : ""}`}
                  type="button"
                  key={image.id}
                  aria-label={`Show image ${index + 1}: ${image.alt_text || product.name}`}
                  aria-pressed={index === selectedImage}
                  onClick={() => setSelectedImage(index)}
                >
                  <ProductVisual image={image} productName={product.name} />
                </button>
              ))}
            </div>
          )}
        </section>

        <section className="product-detail-copy" aria-labelledby="product-title">
          <p className="eyebrow">{product.category.name}</p>
          <h1 id="product-title" className="page-heading">{product.name}</h1>
          <p className="product-detail-price">{formatMoney(product.unit_price, product.currency)}</p>
          {product.rating_count > 0 && <p className="product-detail-rating">{Number(product.rating_average).toFixed(1)} / 5 <span>·</span> {product.rating_count} {product.rating_count === 1 ? "review" : "reviews"}</p>}
          {product.rating_count === 0 && <p className="product-detail-rating">No reviews yet</p>}
          <div className="product-detail-rule" />
          <p className="product-detail-description">{product.description.trim() || "No description has been added for this product."}</p>
          <dl className="product-detail-facts">
            <div><dt>Seller</dt><dd>{product.seller_public_name}</dd></div>
            <div><dt>Availability</dt><dd className={available ? "product-detail-stock" : "product-detail-stock product-detail-stock--empty"}>{available ? `${product.available_quantity} available` : "Currently unavailable"}</dd></div>
            <div><dt>Currency</dt><dd>{product.currency}</dd></div>
          </dl>
          <form className="product-purchase" onSubmit={addToCart}>
            <label className="field-label" htmlFor="product-quantity">Quantity
              <input
                className="field-control product-quantity"
                id="product-quantity"
                type="number"
                min="1"
                max={Math.max(1, product.available_quantity)}
                step="1"
                value={quantity}
                disabled={!available || pending}
                onChange={(event) => setQuantity(event.target.value === "" ? 0 : Number(event.target.value))}
              />
            </label>
            <button className="button-primary product-purchase__button" type="submit" disabled={!available || pending}>
              {!available ? "Unavailable" : pending ? "Adding…" : "Add to cart"}
            </button>
          </form>
          {feedback && <FeedbackMessage tone={feedback.tone}>{feedback.text}</FeedbackMessage>}
          <p className="product-detail-currency-note">The cart uses the product’s listed currency. BDT and USD are never converted or combined.</p>
        </section>
      </div>
    </article>
  );
}

function CatalogMessage({ title, copy, action }: { title: string; copy: string; action: ReactNode }) {
  return <section className="catalog-message content-width"><p className="eyebrow">PinkAnt marketplace</p><h1 className="page-heading">{title}</h1><p className="body-copy">{copy}</p>{action}</section>;
}

export function FoundationPage({ eyebrow, title, copy }: { eyebrow: string; title: string; copy: string }) {
  return (
    <section className="foundation-page content-width">
      <p className="eyebrow">{eyebrow}</p>
      <h1 className="page-heading">{title}</h1>
      <p className="body-copy">{copy}</p>
      <div className="foundation-page__rule" />
      <p className="foundation-page__status">This route and shared layout are ready for its feature checkpoint.</p>
    </section>
  );
}
