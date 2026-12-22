import { NavLink, Outlet } from "react-router";
import { useAuth } from "../../features/auth/AuthContext";
import { PinkAntLogo } from "../brand/PinkAntLogo";

type WorkspaceKind = "seller" | "admin";

const workspaceLinks: Record<WorkspaceKind, { to: string; label: string }[]> = {
  seller: [
    { to: "/seller/products", label: "Products and inventory" },
    { to: "/seller/orders", label: "Orders and fulfillment" },
    { to: "/seller/messages", label: "Buyer messages" },
  ],
  admin: [
    { to: "/admin/seller-applications", label: "Seller applications" },
    { to: "/admin/categories", label: "Categories" },
  ],
};

export function WorkspaceLayout({ kind }: { kind: WorkspaceKind }) {
  const { logout } = useAuth();
  const label = kind === "seller" ? "Seller workspace" : "Administration";
  return (
    <div className={`workspace workspace--${kind}`}>
      <header className="workspace-header">
        <LinkHome />
        <div className="workspace-header__title">
          <span className="eyebrow">PinkAnt</span>
          <strong>{label}</strong>
        </div>
        <div className="workspace-header__actions">
          <NavLink className="workspace-header__back" to="/">Marketplace</NavLink>
          <button className="workspace-signout" type="button" onClick={logout}>Sign out</button>
        </div>
      </header>
      <div className="workspace-layout">
        <aside className="workspace-sidebar" aria-label={`${label} navigation`}>
          <p className="workspace-sidebar__eyebrow">Workspace</p>
          <nav>
            {workspaceLinks[kind].map((item) => (
              <NavLink
                key={item.to}
                className={({ isActive }) => `workspace-nav-link${isActive ? " is-active" : ""}`}
                to={item.to}
                end={item.to === "/seller/products"}
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
          <div className="workspace-sidebar__note">
            <span className="eyebrow">Access</span>
            <p>{kind === "seller" ? "Approved seller account" : "Administrator account"}</p>
          </div>
        </aside>
        <main className="workspace-content"><Outlet /></main>
      </div>
    </div>
  );
}

function LinkHome() {
  return <NavLink to="/" aria-label="PinkAnt marketplace"><PinkAntLogo compact /></NavLink>;
}
