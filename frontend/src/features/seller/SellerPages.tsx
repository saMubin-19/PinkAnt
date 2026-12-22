import { FoundationPage } from "../catalog/Pages";

export function SellerProductsPage() {
  return <FoundationPage eyebrow="Seller workspace" title="Products and inventory" copy="Manage your own products, stock and image metadata using the approved-seller endpoints." />;
}

export function SellerProductCreatePage() {
  return <FoundationPage eyebrow="Seller workspace" title="Add a product" copy="The product editor will follow the backend's category, SKU, price, currency and inventory validation contract." />;
}

export function SellerProductDetailPage() {
  return <FoundationPage eyebrow="Seller workspace" title="Manage product details" copy="Product updates, publishing state, inventory and image metadata are scoped to the authenticated approved seller." />;
}

export function SellerOrdersPage() {
  return <FoundationPage eyebrow="Seller workspace" title="Orders and fulfillment" copy="Review seller-specific orders and submit only the allowed fulfillment transitions." />;
}
