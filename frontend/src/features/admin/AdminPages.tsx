import { FoundationPage } from "../catalog/Pages";

export function SellerApplicationsPage() {
  return <FoundationPage eyebrow="Administration" title="Seller applications" copy="Review pending applications and record an approval or rejection through the existing admin API." />;
}

export function AdminCategoriesPage() {
  return <FoundationPage eyebrow="Administration" title="Category management" copy="Create and update marketplace categories using the admin-only category endpoints." />;
}
