import { useEffect, useState, type FormEvent } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router";
import { useAuth } from "../../features/auth/AuthContext";
import { PinkAntLogo } from "../brand/PinkAntLogo";

const navigationItems = [
  { to: "/products", label: "Discover" },
  { to: "/assistant", label: "Shopping assistant" },
];

export function MarketplaceNavigation() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);
  const [query, setQuery] = useState("");

  useEffect(() => setMenuOpen(false), [location.pathname, location.search]);

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const normalized = query.trim();
    navigate(normalized ? `/products?q=${encodeURIComponent(normalized)}` : "/products");
    setMenuOpen(false);
  }

  return (
    <header className="market-header">
      <div className="market-header__inner content-width">
        <Link className="market-header__brand" to="/" aria-label="PinkAnt home">
          <PinkAntLogo />
        </Link>
        <nav className="market-header__links" aria-label="Marketplace">
          {navigationItems.map((item) => (
            <NavLink
              key={item.to}
              className={({ isActive }) => `market-link${isActive ? " is-active" : ""}`}
              to={item.to}
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
        <form className="market-search" role="search" onSubmit={submitSearch}>
          <label className="sr-only" htmlFor="market-search-input">Search products</label>
          <input
            id="market-search-input"
            name="q"
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search the marketplace"
          />
          <button type="submit" aria-label="Submit search">Search</button>
        </form>
        <div className="market-header__actions">
          <Link className="market-link" to={user ? "/profile" : "/login"}>
            {user ? "Account" : "Sign in"}
          </Link>
          <Link className="market-cart-link" to="/cart">Cart</Link>
          {user && <button className="market-signout" type="button" onClick={logout}>Sign out</button>}
        </div>
        <button
          className="market-menu-toggle"
          type="button"
          aria-controls="market-mobile-menu"
          aria-expanded={menuOpen}
          onClick={() => setMenuOpen((open) => !open)}
        >
          <span>{menuOpen ? "Close" : "Menu"}</span>
        </button>
      </div>
      <nav
        className="market-mobile-menu content-width"
        id="market-mobile-menu"
        aria-label="Mobile marketplace"
        hidden={!menuOpen}
      >
          {navigationItems.map((item) => <NavLink key={item.to} to={item.to}>{item.label}</NavLink>)}
          <Link to={user ? "/profile" : "/login"}>{user ? "My account" : "Sign in"}</Link>
          <Link to="/cart">Shopping cart</Link>
          {user && <button className="market-mobile-signout" type="button" onClick={logout}>Sign out</button>}
          <form className="market-search market-search--mobile" role="search" onSubmit={submitSearch}>
            <label className="sr-only" htmlFor="mobile-market-search-input">Search products</label>
            <input
              id="mobile-market-search-input"
              name="q"
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search the marketplace"
            />
            <button type="submit">Search</button>
          </form>
      </nav>
    </header>
  );
}
