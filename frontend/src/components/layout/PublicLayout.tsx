import { Outlet } from "react-router";
import { MarketplaceFooter } from "./MarketplaceFooter";
import { MarketplaceNavigation } from "./MarketplaceNavigation";

export function PublicLayout() {
  return (
    <div className="site-shell">
      <MarketplaceNavigation />
      <main className="site-main"><Outlet /></main>
      <MarketplaceFooter />
    </div>
  );
}
