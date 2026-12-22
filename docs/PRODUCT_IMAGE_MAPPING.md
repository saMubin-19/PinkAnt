# PinkAnt Static Product Image Mapping

This document maps the development catalog's deterministic SKUs to the static files that may be added later. It does not assert that these files exist, and no `product_images` records should be created until the matching files have been added under `frontend/public/`.

## Storage and API flow

`product_images.storage_key` is a unique relative key, such as `products/fashion/classic-cotton-oversized-t-shirt.webp`. The key must not start with `/`. The seller image API stores metadata only; it does not upload or verify a binary file. Public catalog responses contain `image_url`, built as `PINKANT_PRODUCT_ASSET_BASE_URL` plus the stored key. When that setting is unset, the API returns `image_url: null`.

Vite and Vercel serve files placed under `frontend/public/` from the site root. Therefore the file for a key `products/fashion/example.webp` belongs at `frontend/public/products/fashion/example.webp` and is served by the frontend at `/products/fashion/example.webp`.

Configure the backend asset base per environment:

- Local Vite development: `PINKANT_PRODUCT_ASSET_BASE_URL=http://localhost:5173`
- Production backend: `PINKANT_PRODUCT_ASSET_BASE_URL=https://<the-production-vercel-origin>`

Production must use HTTPS. The API returns an absolute image URL, so the frontend and backend can remain on separate origins. Keep the mapping keys below relative and omit the initial slash in seller API payloads.

Once the corresponding file exists, use the existing authenticated seller endpoint `POST /api/v1/seller/products/{product_id}/images` with the matching `storage_key`, factual `alt_text`, `sort_order: 0`, and `is_primary: true`. Resolve each product ID from the seller product listing by its SKU. No API contract or database schema change is needed. The seller must be approved and own the product.

## Fashion

| SKU | File path under `frontend/public/` | Public path |
| --- | --- | --- |
| `pa-dev-fashion-classic-cotton-oversized-t-shirt` | `products/fashion/classic-cotton-oversized-t-shirt.webp` | `/products/fashion/classic-cotton-oversized-t-shirt.webp` |
| `pa-dev-fashion-cotton-canvas-carryall` | `products/fashion/cotton-canvas-carryall.webp` | `/products/fashion/cotton-canvas-carryall.webp` |
| `pa-dev-fashion-minimalist-linen-shirt` | `products/fashion/minimalist-linen-shirt.webp` | `/products/fashion/minimalist-linen-shirt.webp` |
| `pa-dev-fashion-straight-leg-denim-jeans` | `products/fashion/straight-leg-denim-jeans.webp` | `/products/fashion/straight-leg-denim-jeans.webp` |
| `pa-dev-fashion-everyday-leather-wallet` | `products/fashion/everyday-leather-wallet.webp` | `/products/fashion/everyday-leather-wallet.webp` |
| `pa-dev-fashion-premium-casual-sneakers` | `products/fashion/premium-casual-sneakers.webp` | `/products/fashion/premium-casual-sneakers.webp` |
| `pa-dev-fashion-essential-knit-polo` | `products/fashion/essential-knit-polo.webp` | `/products/fashion/essential-knit-polo.webp` |
| `pa-dev-fashion-structured-crossbody-bag` | `products/fashion/structured-crossbody-bag.webp` | `/products/fashion/structured-crossbody-bag.webp` |

## Electronics

| SKU | File path under `frontend/public/` | Public path |
| --- | --- | --- |
| `pa-dev-electronics-compact-desk-lamp` | `products/electronics/compact-desk-lamp.webp` | `/products/electronics/compact-desk-lamp.webp` |
| `pa-dev-electronics-wireless-bluetooth-headphones` | `products/electronics/wireless-bluetooth-headphones.webp` | `/products/electronics/wireless-bluetooth-headphones.webp` |
| `pa-dev-electronics-portable-power-bank` | `products/electronics/portable-power-bank.webp` | `/products/electronics/portable-power-bank.webp` |
| `pa-dev-electronics-mechanical-keyboard` | `products/electronics/mechanical-keyboard.webp` | `/products/electronics/mechanical-keyboard.webp` |
| `pa-dev-electronics-wireless-optical-mouse` | `products/electronics/wireless-optical-mouse.webp` | `/products/electronics/wireless-optical-mouse.webp` |
| `pa-dev-electronics-usb-c-fast-charger` | `products/electronics/usb-c-fast-charger.webp` | `/products/electronics/usb-c-fast-charger.webp` |
| `pa-dev-electronics-portable-bluetooth-speaker` | `products/electronics/portable-bluetooth-speaker.webp` | `/products/electronics/portable-bluetooth-speaker.webp` |
| `pa-dev-electronics-smart-led-desk-light` | `products/electronics/smart-led-desk-light.webp` | `/products/electronics/smart-led-desk-light.webp` |

## Home & Living

| SKU | File path under `frontend/public/` | Public path |
| --- | --- | --- |
| `pa-dev-home-living-glazed-stoneware-serving-bowl` | `products/home-living/glazed-stoneware-serving-bowl.webp` | `/products/home-living/glazed-stoneware-serving-bowl.webp` |
| `pa-dev-home-living-ceramic-coffee-mug-set` | `products/home-living/ceramic-coffee-mug-set.webp` | `/products/home-living/ceramic-coffee-mug-set.webp` |
| `pa-dev-home-living-minimalist-wall-clock` | `products/home-living/minimalist-wall-clock.webp` | `/products/home-living/minimalist-wall-clock.webp` |
| `pa-dev-home-living-cotton-cushion-cover-set` | `products/home-living/cotton-cushion-cover-set.webp` | `/products/home-living/cotton-cushion-cover-set.webp` |
| `pa-dev-home-living-wooden-serving-tray` | `products/home-living/wooden-serving-tray.webp` | `/products/home-living/wooden-serving-tray.webp` |
| `pa-dev-home-living-modern-table-vase` | `products/home-living/modern-table-vase.webp` | `/products/home-living/modern-table-vase.webp` |
| `pa-dev-home-living-cotton-bedsheet-set` | `products/home-living/cotton-bedsheet-set.webp` | `/products/home-living/cotton-bedsheet-set.webp` |
| `pa-dev-home-living-decorative-storage-basket` | `products/home-living/decorative-storage-basket.webp` | `/products/home-living/decorative-storage-basket.webp` |

## Beauty & Personal Care

| SKU | File path under `frontend/public/` | Public path |
| --- | --- | --- |
| `pa-dev-beauty-personal-care-travel-care-organizer` | `products/beauty-personal-care/travel-care-organizer.webp` | `/products/beauty-personal-care/travel-care-organizer.webp` |
| `pa-dev-beauty-personal-care-gentle-facial-cleanser` | `products/beauty-personal-care/gentle-facial-cleanser.webp` | `/products/beauty-personal-care/gentle-facial-cleanser.webp` |
| `pa-dev-beauty-personal-care-hydrating-face-moisturizer` | `products/beauty-personal-care/hydrating-face-moisturizer.webp` | `/products/beauty-personal-care/hydrating-face-moisturizer.webp` |
| `pa-dev-beauty-personal-care-daily-sunscreen-spf-50` | `products/beauty-personal-care/daily-sunscreen-spf-50.webp` | `/products/beauty-personal-care/daily-sunscreen-spf-50.webp` |
| `pa-dev-beauty-personal-care-essential-makeup-brush-set` | `products/beauty-personal-care/essential-makeup-brush-set.webp` | `/products/beauty-personal-care/essential-makeup-brush-set.webp` |
| `pa-dev-beauty-personal-care-compact-vanity-organizer` | `products/beauty-personal-care/compact-vanity-organizer.webp` | `/products/beauty-personal-care/compact-vanity-organizer.webp` |
| `pa-dev-beauty-personal-care-reusable-makeup-remover-pads` | `products/beauty-personal-care/reusable-makeup-remover-pads.webp` | `/products/beauty-personal-care/reusable-makeup-remover-pads.webp` |
| `pa-dev-beauty-personal-care-personal-grooming-kit` | `products/beauty-personal-care/personal-grooming-kit.webp` | `/products/beauty-personal-care/personal-grooming-kit.webp` |

## Sports & Outdoors

| SKU | File path under `frontend/public/` | Public path |
| --- | --- | --- |
| `pa-dev-sports-outdoors-everyday-sports-outdoors-essential` | `products/sports-outdoors/everyday-sports-outdoors-essential.webp` | `/products/sports-outdoors/everyday-sports-outdoors-essential.webp` |
| `pa-dev-sports-outdoors-adjustable-yoga-mat` | `products/sports-outdoors/adjustable-yoga-mat.webp` | `/products/sports-outdoors/adjustable-yoga-mat.webp` |
| `pa-dev-sports-outdoors-stainless-steel-water-bottle` | `products/sports-outdoors/stainless-steel-water-bottle.webp` | `/products/sports-outdoors/stainless-steel-water-bottle.webp` |
| `pa-dev-sports-outdoors-resistance-band-set` | `products/sports-outdoors/resistance-band-set.webp` | `/products/sports-outdoors/resistance-band-set.webp` |
| `pa-dev-sports-outdoors-lightweight-sports-backpack` | `products/sports-outdoors/lightweight-sports-backpack.webp` | `/products/sports-outdoors/lightweight-sports-backpack.webp` |
| `pa-dev-sports-outdoors-training-jump-rope` | `products/sports-outdoors/training-jump-rope.webp` | `/products/sports-outdoors/training-jump-rope.webp` |
| `pa-dev-sports-outdoors-compact-fitness-roller` | `products/sports-outdoors/compact-fitness-roller.webp` | `/products/sports-outdoors/compact-fitness-roller.webp` |
| `pa-dev-sports-outdoors-outdoor-travel-cap` | `products/sports-outdoors/outdoor-travel-cap.webp` | `/products/sports-outdoors/outdoor-travel-cap.webp` |

## Current behavior and safety

Until a file exists and its metadata is added, catalog responses continue to expose no usable image URL and the customer UI renders its PinkAnt typographic fallback. If a future static URL returns an error, the UI also falls back. Do not add placeholder image rows, guessed external URLs, or image metadata before the corresponding file is present.
