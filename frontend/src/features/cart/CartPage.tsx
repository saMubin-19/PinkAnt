import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router";
import { ProductVisual } from "../catalog/ProductCard";
import type { CatalogProductImage } from "../catalog/catalogApi";
import { useAuth } from "../auth/AuthContext";
import { ApiError } from "../../lib/api/client";
import { formatMoney } from "../../lib/format/currency";
import {
  getCustomerCarts,
  type CartCollectionRead,
  type CartItemRead,
  type CartRead,
  removeCartItem,
  updateCartItemQuantity,
} from "./cartApi";
import "./cart.css";

function primaryImage(images: CatalogProductImage[]): CatalogProductImage | undefined {
  return [...images].sort(
    (left, right) => Number(right.is_primary) - Number(left.is_primary) || left.sort_order - right.sort_order,
  )[0];
}

function errorText(reason: unknown): string {
  return reason instanceof ApiError
    ? reason.message
    : "Your cart could not be updated. Please try again.";
}

function cartItemCountLabel(cart: CartRead): string {
  const itemCount = cart.items.reduce((count, item) => count + item.quantity, 0);
  return `${itemCount} ${itemCount === 1 ? "item" : "items"}`;
}

function CartItemRow({
  item,
  token,
  onCartChange,
}: {
  item: CartItemRead;
  token: string;
  onCartChange: (cart: CartRead) => void;
}) {
  const [quantity, setQuantity] = useState(String(item.quantity));
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => setQuantity(String(item.quantity)), [item.quantity]);

  async function update(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    const requested = Number(quantity);
    if (!Number.isInteger(requested) || requested < 1) {
      setError("Enter a whole quantity of at least one.");
      return;
    }
    if (requested > item.available_quantity) {
      setError(`Only ${item.available_quantity} ${item.available_quantity === 1 ? "unit is" : "units are"} currently available.`);
      return;
    }
    if (requested === item.quantity) return;

    setPending(true);
    try {
      onCartChange(await updateCartItemQuantity(item.id, requested, token));
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setPending(false);
    }
  }

  async function remove() {
    setError(null);
    setPending(true);
    try {
      onCartChange(await removeCartItem(item.id, token));
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setPending(false);
    }
  }

  return (
    <article className="cart-item">
      <Link className="cart-item__visual" to={`/products/${item.product_id}`} aria-label={`View ${item.product_name}`}>
        <ProductVisual image={primaryImage(item.images)} productName={item.product_name} />
      </Link>
      <div className="cart-item__details">
        <p className="cart-item__seller">Sold by {item.seller_public_name}</p>
        <h2><Link to={`/products/${item.product_id}`}>{item.product_name}</Link></h2>
        <p className="cart-item__unit-price">{formatMoney(item.unit_price, item.currency)} each</p>
        <p className={`cart-item__stock${item.is_available ? "" : " cart-item__stock--unavailable"}`}>
          {item.is_available
            ? `${item.available_quantity} ${item.available_quantity === 1 ? "available unit" : "available units"}`
            : "Currently unavailable"}
        </p>
      </div>
      <div className="cart-item__controls">
        <form className="cart-item__quantity-form" onSubmit={update}>
          <label htmlFor={`cart-quantity-${item.id}`}>Quantity</label>
          <div className="cart-item__quantity-actions">
            <input
              id={`cart-quantity-${item.id}`}
              type="number"
              min={1}
              max={item.available_quantity || undefined}
              step={1}
              value={quantity}
              disabled={pending || item.available_quantity === 0}
              onChange={(event) => setQuantity(event.target.value)}
            />
            <button className="button-secondary" type="submit" disabled={pending || item.available_quantity === 0}>
              {pending ? "Saving…" : "Update"}
            </button>
          </div>
        </form>
        <p className="cart-item__line-total">{formatMoney(item.line_total, item.currency)}</p>
        <button className="cart-item__remove" type="button" onClick={remove} disabled={pending}>
          Remove
        </button>
        {error && <p className="cart-item__error" role="alert">{error}</p>}
      </div>
    </article>
  );
}

export function CartPage() {
  const { accessToken } = useAuth();
  const [collection, setCollection] = useState<CartCollectionRead | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [retryKey, setRetryKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    if (!accessToken) {
      setCollection({ carts: [] });
      setLoading(false);
      return () => controller.abort();
    }

    setLoading(true);
    setError(null);
    void getCustomerCarts(accessToken, controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setCollection(result);
      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) setError(errorText(reason));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [accessToken, retryKey]);

  function replaceCart(nextCart: CartRead) {
    setCollection((current) => ({
      carts: current
        ? current.carts.map((cart) => cart.currency === nextCart.currency ? nextCart : cart)
        : [nextCart],
    }));
  }

  const carts = collection?.carts.filter((cart) => cart.items.length > 0) ?? [];

  return (
    <section className="cart-page content-width">
      <header className="cart-page__heading">
        <p className="eyebrow">Your selections</p>
        <h1 className="page-heading">Shopping cart</h1>
        <p className="body-copy">Your saved items and current prices, held in separate currency carts.</p>
      </header>

      {loading && <p className="cart-page__status" role="status">Loading your cart…</p>}
      {!loading && error && (
        <div className="cart-page__error" role="alert">
          <p>{error}</p>
          <button className="button-secondary" type="button" onClick={() => setRetryKey((value) => value + 1)}>Try again</button>
        </div>
      )}
      {!loading && !error && carts.length === 0 && (
        <div className="cart-empty">
          <p className="eyebrow">A little room for something good</p>
          <h2>Your cart is empty.</h2>
          <p className="body-copy">Discover considered everyday finds from PinkAnt sellers.</p>
          <Link className="button-primary" to="/products">Explore the marketplace</Link>
        </div>
      )}

      {!loading && !error && carts.length > 0 && (
        <div className="cart-currencies">
          {carts.map((cart) => (
            <section className="cart-currency" key={cart.currency} aria-labelledby={`cart-${cart.currency}-heading`}>
              <header className="cart-currency__heading">
                <div>
                  <p className="eyebrow">Currency kept separate</p>
                  <h2 id={`cart-${cart.currency}-heading`}>{cart.currency} cart</h2>
                </div>
                <span>{cartItemCountLabel(cart)}</span>
              </header>
              <div className="cart-currency__layout">
                <div className="cart-currency__items">
                  {cart.items.map((item) => (
                    <CartItemRow key={item.id} item={item} token={accessToken ?? ""} onCartChange={replaceCart} />
                  ))}
                </div>
                <aside className="cart-summary" aria-label={`${cart.currency} cart totals`}>
                  <p className="eyebrow">Current total</p>
                  <dl>
                    <div><dt>Subtotal</dt><dd>{formatMoney(cart.subtotal, cart.currency)}</dd></div>
                    <div className="cart-summary__total"><dt>Total before shipping</dt><dd>{formatMoney(cart.total, cart.currency)}</dd></div>
                  </dl>
                  <p>Prices are supplied by the catalog. Shipping is calculated separately for each seller when checkout is available.</p>
                  <Link className="text-link" to="/products">Continue discovering <span aria-hidden="true">→</span></Link>
                </aside>
              </div>
            </section>
          ))}
        </div>
      )}
    </section>
  );
}
