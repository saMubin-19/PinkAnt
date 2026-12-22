import { useEffect, useState, type FormEvent } from "react";
import { FeedbackMessage } from "../../components/ui/FeedbackMessage";
import { ApiError } from "../../lib/api/client";
import { formatMoney } from "../../lib/format/currency";
import { getCategories, type CatalogCategory } from "../catalog/catalogApi";
import { ProductCard } from "../catalog/ProductCard";
import {
  recommendProducts,
  type Recommendations,
  type RecommendationSort,
  type RecommendedAlternative,
} from "./assistantApi";

function alternativeLabel(alternative: RecommendedAlternative): string {
  return alternative.within_budget ? "Within your budget" : "Above your budget";
}

export function AssistantPage() {
  const [categories, setCategories] = useState<CatalogCategory[]>([]);
  const [categoriesLoading, setCategoriesLoading] = useState(true);
  const [categoryError, setCategoryError] = useState(false);
  const [budget, setBudget] = useState("100");
  const [currency, setCurrency] = useState<"BDT" | "USD">("BDT");
  const [categoryIds, setCategoryIds] = useState<string[]>([]);
  const [minimumRating, setMinimumRating] = useState("");
  const [sortBy, setSortBy] = useState<RecommendationSort>("balanced");
  const [resultLimit, setResultLimit] = useState("8");
  const [recommendations, setRecommendations] = useState<Recommendations | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    void getCategories(controller.signal)
      .then((items) => setCategories(items))
      .catch(() => {
        if (!controller.signal.aborted) setCategoryError(true);
      })
      .finally(() => {
        if (!controller.signal.aborted) setCategoriesLoading(false);
      });
    return () => controller.abort();
  }, []);

  function toggleCategory(categoryId: string) {
    setCategoryIds((current) => current.includes(categoryId)
      ? current.filter((id) => id !== categoryId)
      : [...current, categoryId]);
  }

  async function submitPreferences(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setRecommendations(null);

    const normalizedBudget = budget.trim();
    const amount = Number(normalizedBudget);
    if (!normalizedBudget || !Number.isFinite(amount) || amount < 0 || !/^\d{1,10}(\.\d{1,2})?$/.test(normalizedBudget)) {
      setError("Enter a non-negative budget with up to two decimal places.");
      return;
    }

    setLoading(true);
    try {
      const response = await recommendProducts({
        budget: normalizedBudget,
        currency,
        category_ids: categoryIds,
        min_rating: minimumRating || undefined,
        sort_by: sortBy,
        limit: Number(resultLimit),
      });
      setRecommendations(response);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "Recommendations could not be loaded. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  const hasRecommendations = Boolean(recommendations?.items.length || recommendations?.alternatives.length);

  return (
    <section className="assistant-page content-width">
      <header className="assistant-heading">
        <p className="eyebrow">PinkAnt Smart Shopping Assistant</p>
        <h1 className="page-heading">Find a good fit for your budget.</h1>
        <p className="body-copy">Choose a currency, set a budget and tell us what matters. Recommendations use current product prices, availability and ratings from the PinkAnt catalog.</p>
      </header>

      <form className="assistant-form" onSubmit={submitPreferences}>
        <section className="assistant-form__budget" aria-label="Budget preferences">
          <label className="field-label" htmlFor="assistant-budget">
            Your budget
            <input
              className="field-control"
              id="assistant-budget"
              type="number"
              min="0"
              max="9999999999.99"
              step="0.01"
              inputMode="decimal"
              value={budget}
              onChange={(event) => setBudget(event.target.value)}
              required
            />
          </label>
          <label className="field-label" htmlFor="assistant-currency">
            Currency
            <select className="field-control" id="assistant-currency" value={currency} onChange={(event) => setCurrency(event.target.value as "BDT" | "USD")}>
              <option value="BDT">BDT — Bangladeshi taka</option>
              <option value="USD">USD — US dollar</option>
            </select>
          </label>
        </section>

        <fieldset className="assistant-categories">
          <legend>Categories <span>(optional)</span></legend>
          {categoriesLoading && <p className="assistant-help" role="status">Loading categories…</p>}
          {categoryError && <p className="assistant-help assistant-help--error">Categories are unavailable. You can still search all categories.</p>}
          {!categoriesLoading && !categoryError && categories.length === 0 && <p className="assistant-help">No active categories are available yet.</p>}
          {categories.length > 0 && (
            <div className="assistant-categories__options">
              {categories.map((category) => (
                <label className="assistant-category-option" key={category.id}>
                  <input
                    type="checkbox"
                    value={category.id}
                    checked={categoryIds.includes(category.id)}
                    onChange={() => toggleCategory(category.id)}
                  />
                  <span>{category.name}</span>
                </label>
              ))}
            </div>
          )}
        </fieldset>

        <section className="assistant-form__preferences" aria-label="Additional shopping preferences">
          <label className="field-label" htmlFor="assistant-rating">
            Minimum rating
            <select className="field-control" id="assistant-rating" value={minimumRating} onChange={(event) => setMinimumRating(event.target.value)}>
              <option value="">Any rating</option>
              <option value="3.5">3.5 and up</option>
              <option value="4">4 and up</option>
              <option value="4.5">4.5 and up</option>
            </select>
          </label>
          <label className="field-label" htmlFor="assistant-sort">
            Prioritize
            <select className="field-control" id="assistant-sort" value={sortBy} onChange={(event) => setSortBy(event.target.value as RecommendationSort)}>
              <option value="balanced">Balanced match</option>
              <option value="price">Lower price</option>
              <option value="rating">Higher ratings</option>
            </select>
          </label>
          <label className="field-label" htmlFor="assistant-limit">
            Results
            <select className="field-control" id="assistant-limit" value={resultLimit} onChange={(event) => setResultLimit(event.target.value)}>
              <option value="4">4 products</option>
              <option value="8">8 products</option>
              <option value="12">12 products</option>
              <option value="20">20 products</option>
            </select>
          </label>
        </section>

        <p className="assistant-currency-note">BDT and USD prices are kept separate. No currency conversion is used.</p>
        {error && <FeedbackMessage tone="error">{error}</FeedbackMessage>}
        <button className="button-primary assistant-submit" type="submit" disabled={loading}>
          {loading ? "Finding recommendations…" : "Find recommendations"}
        </button>
      </form>

      <section className="assistant-results" aria-labelledby="assistant-results-heading" aria-live="polite">
        <div className="assistant-results__heading">
          <div>
            <p className="eyebrow">Rule-based recommendations</p>
            <h2 id="assistant-results-heading">{recommendations ? "Your matches" : "Ready when you are"}</h2>
          </div>
          {recommendations && <p className="assistant-results__budget">Budget: {formatMoney(recommendations.budget, recommendations.currency)}</p>}
        </div>
        {loading && <p className="assistant-status" role="status">Checking current prices, ratings and availability…</p>}
        {recommendations && !hasRecommendations && (
          <div className="assistant-empty">
            <h3>No available matches for these preferences.</h3>
            <p>Try a higher budget, a lower minimum rating or selecting more categories.</p>
          </div>
        )}
        {recommendations?.items.length ? (
          <>
            <div className="assistant-results__subheading"><h3>Recommended for you</h3><span>{recommendations.items.length} matches</span></div>
            <div className="assistant-product-grid">
              {recommendations.items.map((item) => (
                <div className="assistant-product" key={item.product.id}>
                  <ProductCard product={item.product} />
                  <ul className="assistant-product__reasons">{item.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
                </div>
              ))}
            </div>
          </>
        ) : null}
        {recommendations?.alternatives.length ? (
          <div className="assistant-alternatives">
            <div className="assistant-results__subheading"><h3>Other options to consider</h3><span>Outside one or more selected preferences</span></div>
            <div className="assistant-product-grid">
              {recommendations.alternatives.map((item) => (
                <div className="assistant-product" key={item.product.id}>
                  <p className={`assistant-alternative-label${item.within_budget ? "" : " assistant-alternative-label--over"}`}>{alternativeLabel(item)}</p>
                  <ProductCard product={item.product} />
                  <ul className="assistant-product__reasons">{item.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
                </div>
              ))}
            </div>
          </div>
        ) : null}
      </section>
    </section>
  );
}
