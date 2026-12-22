import { FoundationPage } from "../catalog/Pages";

export function OrdersPage() {
  return <FoundationPage eyebrow="Your purchases" title="Orders and delivery" copy="Your order history and current delivery status will be connected to the customer order endpoints." />;
}

export function OrderDetailPage() {
  return <FoundationPage eyebrow="Order detail" title="Follow every part of your order" copy="Seller-specific fulfillment status, shipping details and verified payment state will be displayed from the order response." />;
}
