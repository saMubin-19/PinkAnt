import { Link } from "react-router";
import { useEffect, useState } from "react";
import { formatMoney } from "../../lib/format/currency";
import type { CatalogProduct, CatalogProductImage } from "./catalogApi";

function orderedImages(images: CatalogProductImage[]): CatalogProductImage[] {
  return [...images].sort((left, right) => Number(right.is_primary) - Number(left.is_primary) || left.sort_order - right.sort_order);
}

export function ProductVisual({
  image,
  productName,
  className = "",
}: {
  image?: CatalogProductImage;
  productName: string;
  className?: string;
}) {
  const [failedUrl, setFailedUrl] = useState<string | null>(null);
  const source = image?.image_url ?? null;
  const unavailable = !source || failedUrl === source;

  useEffect(() => setFailedUrl(null), [source]);

  if (unavailable) {
    return (
      <div className={`product-visual product-visual--empty ${className}`} role="img" aria-label={`${productName} image unavailable`}>
        <span aria-hidden="true">{productName}</span>
      </div>
    );
  }

  return (
    <img
      className={`product-visual ${className}`}
      src={source}
      alt={image?.alt_text || productName}
      loading="lazy"
      onError={() => setFailedUrl(source)}
    />
  );
}

export function primaryProductImage(product: CatalogProduct): CatalogProductImage | undefined {
  return orderedImages(product.images).find((image) => Boolean(image.image_url)) ?? orderedImages(product.images)[0];
}

export function ProductCard({ product, index = 0 }: { product: CatalogProduct; index?: number }) {
  const image = primaryProductImage(product);
  return (
    <article className={`product-card${index === 0 ? " product-card--lead" : ""}`}>
      <Link className="product-card__media" to={`/products/${product.id}`} aria-label={`View ${product.name}`}>
        <ProductVisual image={image} productName={product.name} />
      </Link>
      <div className="product-card__details">
        <div className="product-card__topline">
          <p className="product-card__category">{product.category.name}</p>
          {product.in_stock && product.available_quantity > 0
            ? <span className="product-card__availability">Available</span>
            : <span className="product-card__availability product-card__availability--muted">Unavailable</span>}
        </div>
        <Link className="product-card__title-link" to={`/products/${product.id}`}>
          <h3>{product.name}</h3>
        </Link>
        <div className="product-card__meta">
          <p className="product-card__price">{formatMoney(product.unit_price, product.currency)}</p>
          {product.seller_public_name && <p className="product-card__seller">Sold by {product.seller_public_name}</p>}
        </div>
        {product.rating_count > 0 && (
          <p className="product-card__rating" aria-label={`Rated ${product.rating_average} from ${product.rating_count} reviews`}>
            {Number(product.rating_average).toFixed(1)} <span aria-hidden="true">·</span> {product.rating_count} {product.rating_count === 1 ? "review" : "reviews"}
          </p>
        )}
      </div>
    </article>
  );
}
