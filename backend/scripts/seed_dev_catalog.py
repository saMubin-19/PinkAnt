"""Seed a repeatable 40-product local catalog through existing product services.

Run from ``backend`` with ``python -m scripts.seed_dev_catalog --apply``.
The command requires development settings, a loopback PostgreSQL target named
``eCommerce_UIU``, five known active categories, and exactly one approved seller.
It preserves existing products and never creates image metadata or binary assets.
"""

from __future__ import annotations

import argparse
import hashlib
import ipaddress
import re
import sys
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal, Sequence

from sqlalchemy import or_, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.migration_safety import validate_application_database_url
from app.db.session import SessionLocal, dispose_engine, get_engine
from app.models.catalog import Category, Inventory, Product
from app.models.identity import SellerProfile
from app.schemas.catalog import ProductCreateRequest
from app.services.products import create_seller_product, update_seller_product_status


EXPECTED_ACTIVE_CATEGORY_COUNT = 5
EXPECTED_PRODUCTS_PER_CATEGORY = 8
EXPECTED_TOTAL_PRODUCTS = 40
REQUIRED_EXISTING_PRODUCTS = frozenset(
    {
        "Classic Cotton Oversized T-Shirt",
        "Cotton Canvas Carryall",
        "Compact Desk Lamp",
        "Glazed Stoneware Serving Bowl",
        "Travel Care Organizer",
        "Everyday Sports & Outdoors Essential",
    }
)
CategoryKey = Literal["fashion", "electronics", "home-living", "beauty-personal-care", "sports-outdoors"]
Currency = Literal["BDT", "USD"]


class SeedSafetyError(RuntimeError):
    """Raised when development-only preconditions are not met."""


class SeedConflictError(RuntimeError):
    """Raised when current catalog state conflicts with the requested seed."""


@dataclass(frozen=True)
class ProductSeed:
    category_key: CategoryKey
    category: Category
    request: ProductCreateRequest
    required_existing: bool = False


@dataclass(frozen=True)
class SeedSummary:
    created: tuple[str, ...]
    already_present: tuple[str, ...]
    active_per_category: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class _Definition:
    category: CategoryKey
    name: str
    description: str
    attributes: dict[str, object]
    price: Decimal
    currency: Currency
    stock: int
    required_existing: bool = False
    legacy_name: str | None = None


def _definition(
    category: CategoryKey,
    name: str,
    description: str,
    attributes: dict[str, object],
    price: str,
    currency: Currency,
    stock: int,
    *,
    required_existing: bool = False,
    legacy_name: str | None = None,
) -> _Definition:
    return _Definition(
        category=category,
        name=name,
        description=f"{description} Development sample listing.",
        attributes=attributes,
        price=Decimal(price),
        currency=currency,
        stock=stock,
        required_existing=required_existing,
        legacy_name=legacy_name,
    )


_CATALOG: tuple[_Definition, ...] = (
    # Fashion
    _definition("fashion", "Classic Cotton Oversized T-Shirt", "A relaxed crew-neck tee cut from mid-weight cotton jersey for casual everyday wear.", {"material": "cotton jersey", "fit": "oversized", "neckline": "crew", "care": "machine wash cold"}, "1450.00", "BDT", 22, required_existing=True),
    _definition("fashion", "Cotton Canvas Carryall", "A sturdy cotton-canvas carryall for daily errands, with an open shape that folds flat between uses.", {"material": "cotton canvas", "closure": "open top", "approximate_width_cm": 36, "approximate_height_cm": 40}, "1250.00", "BDT", 18, required_existing=True, legacy_name="Cotton Canvas Carryall"),
    _definition("fashion", "Minimalist Linen Shirt", "A clean-lined long-sleeve shirt in a breathable linen blend, finished with a button front and single chest pocket.", {"material": "linen blend", "sleeve": "long", "closure": "button front", "pockets": 1}, "2850.00", "BDT", 12),
    _definition("fashion", "Straight-Leg Denim Jeans", "Classic five-pocket denim with a straight leg and mid-rise waist for an easy everyday fit.", {"material": "cotton denim", "fit": "straight leg", "rise": "mid-rise", "pockets": 5}, "48.00", "USD", 10),
    _definition("fashion", "Everyday Leather Wallet", "A compact bifold wallet with card slots and a full-length note compartment.", {"material": "leather", "format": "bifold", "card_slots": 6, "note_compartments": 1}, "1650.00", "BDT", 14),
    _definition("fashion", "Premium Casual Sneakers", "Low-profile lace-up sneakers with a cushioned insole and durable rubber outsole.", {"upper": "synthetic leather", "closure": "lace-up", "sole": "rubber", "style": "low-top"}, "64.00", "USD", 9),
    _definition("fashion", "Essential Knit Polo", "A short-sleeve knit polo with a two-button placket and ribbed collar for smart-casual wear.", {"material": "cotton knit", "sleeve": "short", "closure": "two-button placket", "collar": "ribbed"}, "2100.00", "BDT", 16),
    _definition("fashion", "Structured Crossbody Bag", "A compact structured bag with an adjustable strap and zip closure for daily essentials.", {"outer_material": "vegan leather", "closure": "zipper", "strap": "adjustable", "compartments": 2}, "39.00", "USD", 11),
    # Electronics
    _definition("electronics", "Compact Desk Lamp", "A compact task lamp for a desk or bedside table, with USB-C power and an adjustable head.", {"power_source": "USB-C", "finish": "matte charcoal", "adjustable_head": True, "included": "lamp and cable"}, "42.00", "USD", 11, required_existing=True, legacy_name="Compact Desk Lamp"),
    _definition("electronics", "Wireless Bluetooth Headphones", "Over-ear wireless headphones with cushioned ear pads, fold-flat hinges, and Bluetooth connectivity.", {"type": "over-ear", "connectivity": "Bluetooth", "microphone": True, "foldable": True}, "55.00", "USD", 13),
    _definition("electronics", "Portable Power Bank", "A pocket-sized power bank with two output ports and a battery-level indicator for travel use.", {"capacity_mAh": 10000, "outputs": 2, "input": "USB-C", "indicator": "LED level"}, "2400.00", "BDT", 17),
    _definition("electronics", "Mechanical Keyboard", "A full-size mechanical keyboard with tactile switches, a detachable cable, and adjustable feet.", {"layout": "full-size", "switch_type": "tactile", "connection": "wired USB-C", "adjustable_feet": True}, "72.00", "USD", 8),
    _definition("electronics", "Wireless Optical Mouse", "A wireless optical mouse with a scroll wheel, adjustable sensitivity, and a compact receiver.", {"sensor": "optical", "connection": "2.4 GHz receiver", "buttons": 4, "power": "AA battery"}, "1250.00", "BDT", 20),
    _definition("electronics", "USB-C Fast Charger", "A compact single-port USB-C wall charger for compatible phones and small electronics.", {"port": "USB-C", "maximum_output_w": 30, "plug_type": "local compatible", "included": "charger"}, "19.00", "USD", 18),
    _definition("electronics", "Portable Bluetooth Speaker", "A portable speaker with Bluetooth pairing, a carry loop, and physical playback controls.", {"connectivity": "Bluetooth", "controls": "physical buttons", "carry_loop": True, "charging": "USB-C"}, "3200.00", "BDT", 10),
    _definition("electronics", "Smart LED Desk Light", "A dimmable LED desk light with touch controls and a flexible neck for directing light across a work surface.", {"light_source": "LED", "brightness": "dimmable", "controls": "touch", "neck": "flexible"}, "29.00", "USD", 12),
    # Home & Living
    _definition("home-living", "Glazed Stoneware Serving Bowl", "A glazed stoneware serving bowl with a gently raised rim for everyday table use.", {"material": "glazed stoneware", "finish": "warm ivory glaze", "capacity_ml": 800, "package_quantity": 1}, "1850.00", "BDT", 9, required_existing=True, legacy_name="Glazed Stoneware Serving Bowl"),
    _definition("home-living", "Ceramic Coffee Mug Set", "A coordinated pair of ceramic mugs with comfortable handles for coffee or tea at home.", {"material": "ceramic", "set_quantity": 2, "capacity_ml_each": 320, "dishwasher_safe": True}, "1600.00", "BDT", 15),
    _definition("home-living", "Minimalist Wall Clock", "A quiet, easy-to-read wall clock with a clean face and a neutral frame for indoor rooms.", {"frame": "wood composite", "diameter_cm": 30, "display": "analog", "power": "1 AA battery"}, "35.00", "USD", 8),
    _definition("home-living", "Cotton Cushion Cover Set", "A set of two plain-weave cotton cushion covers with concealed zip closures.", {"material": "cotton", "set_quantity": 2, "size_cm": "45 x 45", "closure": "concealed zipper"}, "1850.00", "BDT", 16),
    _definition("home-living", "Wooden Serving Tray", "A rectangular serving tray with raised edges and side grips for carrying cups or small dishes.", {"material": "rubberwood", "shape": "rectangular", "raised_edges": True, "handles": "side grips"}, "28.00", "USD", 10),
    _definition("home-living", "Modern Table Vase", "A simple table vase with a narrow neck and stable base for a small arrangement or display.", {"material": "ceramic", "finish": "matte", "height_cm": 22, "opening": "narrow neck"}, "1750.00", "BDT", 12),
    _definition("home-living", "Cotton Bedsheet Set", "A cotton bedsheet set with a flat sheet, fitted sheet, and two matching pillow covers.", {"material": "cotton", "set_contents": ["flat sheet", "fitted sheet", "2 pillow covers"], "bed_size": "queen", "care": "machine wash"}, "54.00", "USD", 7),
    _definition("home-living", "Decorative Storage Basket", "A woven storage basket with integrated handles for organizing light household items.", {"material": "woven cotton rope", "shape": "round", "handles": 2, "use": "indoor storage"}, "1400.00", "BDT", 13),
    # Beauty & Personal Care
    _definition("beauty-personal-care", "Travel Care Organizer", "A zippered organizer for keeping daily care items together while travelling.", {"material": "woven polyester", "closure": "zipper", "compartments": 3, "care": "wipe clean"}, "14.00", "USD", 15, required_existing=True, legacy_name="Travel Care Organizer"),
    _definition("beauty-personal-care", "Gentle Facial Cleanser", "A rinse-off facial cleanser in a pump bottle, presented as a development sample for catalog testing.", {"format": "rinse-off cleanser", "volume_ml": 150, "container": "pump bottle", "skin_claims": "not specified"}, "980.00", "BDT", 18),
    _definition("beauty-personal-care", "Hydrating Face Moisturizer", "A daily face moisturizer in a compact jar with a smooth, lightweight texture.", {"format": "face moisturizer", "volume_ml": 50, "container": "jar", "fragrance": "not specified"}, "18.00", "USD", 14),
    _definition("beauty-personal-care", "Daily Sunscreen SPF 50", "A development sample sunscreen listing labelled SPF 50; product efficacy is not independently verified.", {"labelled_spf": 50, "volume_ml": 50, "format": "cream", "efficacy_verified": False}, "1350.00", "BDT", 16),
    _definition("beauty-personal-care", "Essential Makeup Brush Set", "A set of everyday makeup brushes stored in a zip pouch for organized storage.", {"set_quantity": 6, "bristle_type": "synthetic", "pouch_included": True, "care": "hand wash"}, "22.00", "USD", 11),
    _definition("beauty-personal-care", "Compact Vanity Organizer", "A small compartment organizer for arranging personal-care items on a vanity or shelf.", {"material": "clear acrylic", "compartments": 4, "stackable": False, "use": "countertop"}, "1600.00", "BDT", 12),
    _definition("beauty-personal-care", "Reusable Makeup Remover Pads", "A washable set of soft reusable pads supplied with a small storage pouch.", {"set_quantity": 10, "material": "cotton blend", "reusable": True, "pouch_included": True}, "12.00", "USD", 20),
    _definition("beauty-personal-care", "Personal Grooming Kit", "A compact personal grooming kit arranged in a zip case for home or travel storage.", {"case": "zip case", "tools_included": ["comb", "nail clipper", "tweezers"], "package_quantity": 1}, "1900.00", "BDT", 9),
    # Sports & Outdoors
    _definition("sports-outdoors", "Everyday Sports & Outdoors Essential", "A versatile development sample listing for everyday sport and outdoor use, ready for local catalog testing.", {"category": "sports and outdoors", "item_type": "everyday essential", "package_quantity": 1}, "890.00", "BDT", 12, required_existing=True, legacy_name="Everyday Sports & Outdoors Essential"),
    _definition("sports-outdoors", "Adjustable Yoga Mat", "A cushioned exercise mat with a textured surface and a carry strap for studio or home sessions.", {"material": "TPE", "thickness_mm": 6, "texture": "non-slip pattern", "carry_strap": True}, "28.00", "USD", 10),
    _definition("sports-outdoors", "Stainless Steel Water Bottle", "A reusable stainless-steel bottle with a screw-top lid for carrying water during daily activities.", {"material": "stainless steel", "capacity_ml": 750, "lid": "screw top", "insulated": False}, "1250.00", "BDT", 18),
    _definition("sports-outdoors", "Resistance Band Set", "A set of resistance bands in several tension levels, packed in a drawstring storage pouch.", {"set_quantity": 5, "levels": ["light", "medium", "heavy"], "pouch_included": True, "material": "latex"}, "25.00", "USD", 14),
    _definition("sports-outdoors", "Lightweight Sports Backpack", "A lightweight backpack with a main compartment, front pocket, and adjustable shoulder straps.", {"capacity_l": 20, "material": "polyester", "compartments": 2, "shoulder_straps": "adjustable"}, "2900.00", "BDT", 9),
    _definition("sports-outdoors", "Training Jump Rope", "An adjustable training jump rope with hand grips and a simple length adjustment mechanism.", {"rope_length_m": 3, "adjustable": True, "grip": "foam", "bearings": False}, "15.00", "USD", 16),
    _definition("sports-outdoors", "Compact Fitness Roller", "A compact foam roller for general warm-up and cool-down routines.", {"material": "EVA foam", "length_cm": 33, "surface": "textured", "use": "exercise accessory"}, "980.00", "BDT", 11),
    _definition("sports-outdoors", "Outdoor Travel Cap", "A lightweight cap with an adjustable back strap for casual outdoor use.", {"material": "cotton twill", "closure": "adjustable strap", "brim": "curved", "size": "adjustable"}, "18.00", "USD", 15),
)


def validate_development_target(settings: Settings) -> None:
    """Reject production, remote, and unexpected database targets before access."""
    if settings.environment != "development":
        raise SeedSafetyError("The catalog seed only runs when PINKANT_ENVIRONMENT=development.")
    if settings.database_url is None:
        raise SeedSafetyError("PINKANT_DATABASE_URL is required for local development seeding.")

    raw_url = settings.database_url.get_secret_value()
    try:
        validate_application_database_url(raw_url)
        parsed_url = make_url(raw_url)
    except (TypeError, ValueError) as exc:
        raise SeedSafetyError(str(exc)) from None

    if parsed_url.host is None:
        raise SeedSafetyError("The development database must use a loopback host.")
    host = parsed_url.host.lower()
    is_loopback = host == "localhost"
    if not is_loopback:
        try:
            is_loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            is_loopback = False
    if not is_loopback:
        raise SeedSafetyError("The development seed refuses non-loopback database hosts.")


def _category_key(category: Category) -> CategoryKey:
    normalized = re.sub(r"[^a-z0-9]", "", f"{category.slug} {category.name}".casefold())
    groups: tuple[tuple[CategoryKey, tuple[str, ...]], ...] = (
        ("fashion", ("fashion", "clothing", "apparel")),
        ("electronics", ("electronics", "electronic", "technology")),
        ("home-living", ("homeliving", "homeandliving", "household")),
        ("beauty-personal-care", ("beautypersonalcare", "beauty", "personalcare")),
        ("sports-outdoors", ("sportsoutdoors", "sports", "outdoors")),
    )
    matches = [key for key, terms in groups if any(term in normalized for term in terms)]
    if len(matches) != 1:
        raise SeedSafetyError(f"The active category '{category.name}' does not map to one requested catalog category.")
    return matches[0]


def _slug_piece(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")
    if not slug:
        raise SeedSafetyError("A product name could not produce a stable SKU.")
    return slug


def _name_aliases(seed: ProductSeed) -> frozenset[str]:
    names = {seed.request.name.casefold()}
    if seed.required_existing:
        names.add(seed.request.name.casefold() + f" — {seed.category.name}".casefold())
    definition = next(item for item in _CATALOG if item.name == seed.request.name)
    if definition.legacy_name:
        names.add(definition.legacy_name.casefold() + f" — {seed.category.name}".casefold())
        names.add(definition.legacy_name.casefold())
    return frozenset(names)


def _matches_seed_name(product: Product, seed: ProductSeed) -> bool:
    return product.name.strip().casefold() in _name_aliases(seed)


def build_product_seeds(categories: Sequence[Category]) -> tuple[ProductSeed, ...]:
    """Build the requested 40 validated records using exact active categories."""
    if len(categories) != EXPECTED_ACTIVE_CATEGORY_COUNT:
        raise SeedSafetyError(
            f"Expected exactly {EXPECTED_ACTIVE_CATEGORY_COUNT} active categories; found {len(categories)}."
        )
    if any(not category.is_active for category in categories):
        raise SeedSafetyError("All seed categories must be active.")
    category_by_key: dict[CategoryKey, Category] = {}
    for category in categories:
        key = _category_key(category)
        if key in category_by_key:
            raise SeedSafetyError("Active categories do not map one-to-one to the requested five categories.")
        category_by_key[key] = category
    expected_keys: set[CategoryKey] = {
        "fashion", "electronics", "home-living", "beauty-personal-care", "sports-outdoors"
    }
    if set(category_by_key) != expected_keys:
        raise SeedSafetyError("The five active categories do not match the requested catalog categories.")
    if len({category.id for category in categories}) != EXPECTED_ACTIVE_CATEGORY_COUNT:
        raise SeedSafetyError("Active categories must have unique identifiers.")

    seeds: list[ProductSeed] = []
    for definition in _CATALOG:
        category = category_by_key[definition.category]
        stable_key = f"{definition.category}-{_slug_piece(definition.name)}"
        request = ProductCreateRequest(
            category_id=category.id,
            sku=f"pa-dev-{stable_key}",
            slug=f"pinkant-dev-{stable_key}",
            name=definition.name,
            description=definition.description,
            attributes=definition.attributes,
            unit_price=definition.price,
            currency=definition.currency,
            stock_on_hand=definition.stock,
        )
        seeds.append(
            ProductSeed(
                category_key=definition.category,
                category=category,
                request=request,
                required_existing=definition.required_existing,
            )
        )
    if len(seeds) != EXPECTED_TOTAL_PRODUCTS:
        raise SeedSafetyError("The built-in catalog definition is incomplete.")
    counts = {key: sum(seed.category_key == key for seed in seeds) for key in expected_keys}
    if any(count != EXPECTED_PRODUCTS_PER_CATEGORY for count in counts.values()):
        raise SeedSafetyError("The built-in catalog must contain exactly eight products per category.")
    return tuple(seeds)


def seed_active_products(session: Session, seller: SellerProfile, categories: Sequence[Category]) -> SeedSummary:
    """Add missing catalog entries without changing any existing product row."""
    if seller.application_status != "approved":
        raise SeedSafetyError("The selected seller profile is not approved.")
    seeds = build_product_seeds(categories)
    category_ids = [category.id for category in categories]
    seed_skus = [seed.request.sku for seed in seeds]
    current_products = session.scalars(
        select(Product).where(
            or_(Product.category_id.in_(category_ids), Product.sku.in_(seed_skus))
        )
    ).all()

    matches: dict[tuple[CategoryKey, str], list[Product]] = {}
    seeds_by_sku = {seed.request.sku: seed for seed in seeds}
    active_target_keys: set[tuple[CategoryKey, str]] = set()
    for product in current_products:
        if product.sku in seeds_by_sku:
            seed = seeds_by_sku[product.sku]
            if product.category_id != seed.category.id or not _matches_seed_name(product, seed):
                raise SeedConflictError("A deterministic development SKU is already used by a different product.")

        if product.category_id not in category_ids:
            continue
        category_key = _category_key(next(category for category in categories if category.id == product.category_id))
        matching_seeds = [
            seed for seed in seeds
            if seed.category_key == category_key and _matches_seed_name(product, seed)
        ]
        if len(matching_seeds) > 1:
            raise SeedConflictError("An existing product name matches multiple requested catalog items.")
        if not matching_seeds:
            if product.status == "active":
                raise SeedConflictError(
                    f"Active product '{product.name}' is outside the requested 40-product catalog; no existing product was changed."
                )
            continue
        if product.status != "active":
            raise SeedConflictError(
                f"Requested catalog item '{product.name}' exists but is not active; it was left unchanged."
            )
        seed_key = (category_key, matching_seeds[0].request.name)
        matches.setdefault(seed_key, []).append(product)
        active_target_keys.add(seed_key)

    if any(len(products) > 1 for products in matches.values()):
        raise SeedConflictError("More than one existing product matches a requested catalog item.")

    missing_required = [
        seed.request.name
        for seed in seeds
        if seed.required_existing and (seed.category_key, seed.request.name) not in active_target_keys
    ]
    if missing_required:
        raise SeedConflictError(
            "Expected existing published catalog products are missing: " + ", ".join(missing_required)
        )

    for products in matches.values():
        product = products[0]
        if session.get(Inventory, product.id) is None:
            raise SeedConflictError(f"Existing product '{product.name}' has no inventory record.")

    created: list[str] = []
    already_present: list[str] = []
    for seed in seeds:
        key = (seed.category_key, seed.request.name)
        if key in active_target_keys:
            already_present.append(seed.request.name)
            continue
        product_read = create_seller_product(session, seller, seed.request)
        update_seller_product_status(session, seller.id, product_read.id, "active")
        created.append(seed.request.name)
        active_target_keys.add(key)

    per_category = tuple(
        (category.name, sum(seed.category_key == _category_key(category) and (seed.category_key, seed.request.name) in active_target_keys for seed in seeds))
        for category in categories
    )
    if len(active_target_keys) != EXPECTED_TOTAL_PRODUCTS or any(
        count != EXPECTED_PRODUCTS_PER_CATEGORY for _, count in per_category
    ):
        raise SeedConflictError("The resulting active catalog did not reach exactly eight products per category.")
    return SeedSummary(
        created=tuple(created),
        already_present=tuple(already_present),
        active_per_category=per_category,
    )


def _approved_seller_and_categories(session: Session) -> tuple[SellerProfile, list[Category]]:
    sellers = session.scalars(
        select(SellerProfile)
        .where(SellerProfile.application_status == "approved")
        .order_by(SellerProfile.id)
    ).all()
    if len(sellers) != 1:
        raise SeedSafetyError(f"Expected exactly one approved seller profile; found {len(sellers)}.")

    categories = session.scalars(
        select(Category)
        .where(Category.is_active.is_(True))
        .order_by(Category.sort_order, Category.name, Category.id)
    ).all()
    if len(categories) != EXPECTED_ACTIVE_CATEGORY_COUNT:
        raise SeedSafetyError(
            f"Expected exactly {EXPECTED_ACTIVE_CATEGORY_COUNT} active categories; found {len(categories)}."
        )
    return sellers[0], categories


def run_seed(settings: Settings) -> SeedSummary:
    """Open one transaction and seed only after every target guard passes."""
    validate_development_target(settings)
    session = SessionLocal(bind=get_engine())
    try:
        with session.begin():
            seller, categories = _approved_seller_and_categories(session)
            summary = seed_active_products(session, seller, categories)
        return summary
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create repeatable development-only PinkAnt catalog products.")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Confirm that the development-only catalog transaction may be committed.",
    )
    args = parser.parse_args(argv)
    if not args.apply:
        print("No changes made. Pass --apply to seed the local development catalog.")
        return 2

    try:
        summary = run_seed(get_settings())
    except SeedSafetyError as exc:
        print(f"Seed refused: {exc}", file=sys.stderr)
        return 2
    except SeedConflictError as exc:
        print(f"Seed stopped without committing changes: {exc}", file=sys.stderr)
        return 2
    except Exception:
        # Do not print DBAPI exceptions because they can contain connection data.
        print("Seed failed and its transaction was rolled back. Check local PostgreSQL and backend configuration.", file=sys.stderr)
        return 1
    finally:
        dispose_engine()

    print(f"Created and published: {len(summary.created)}")
    for name in summary.created:
        print(f"  + {name}")
    print(f"Already present: {len(summary.already_present)}")
    for name in summary.already_present:
        print(f"  = {name}")
    for category_name, count in summary.active_per_category:
        print(f"Active in {category_name}: {count}")
    print("Image metadata: none (development image storage is not configured).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
