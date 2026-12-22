import { Link } from "react-router";
import { PinkAntLogo } from "../brand/PinkAntLogo";

function ComingSoon({ children }: { children: string }) {
  return <span className="footer-coming-soon">{children} <span>(information coming soon)</span></span>;
}

export function MarketplaceFooter() {
  return (
    <footer className="market-footer">
      <div className="market-footer__main content-width">
        <section className="market-footer__brand" aria-labelledby="footer-brand-title">
          <Link to="/" aria-label="PinkAnt home"><PinkAntLogo compact tone="dark" /></Link>
          <h2 id="footer-brand-title" className="sr-only">About PinkAnt</h2>
          <p>A considered place to discover useful finds from independent sellers.</p>
        </section>
        <nav className="footer-column" aria-label="Explore PinkAnt">
          <h2>Explore</h2>
          <Link to="/products?sort=newest">New arrivals</Link>
          <Link to="/products">Categories</Link>
          <Link to="/products?sort=rating">Popular products</Link>
          <Link to="/assistant">Smart Shopping Assistant</Link>
        </nav>
        <nav className="footer-column" aria-label="Customer links">
          <h2>Customer</h2>
          <Link to="/profile">My account</Link>
          <Link to="/orders">My orders</Link>
          <Link to="/messages">Messages</Link>
          <ComingSoon>Become a seller</ComingSoon>
        </nav>
        <div className="footer-column">
          <h2>Support</h2>
          <ComingSoon>Contact</ComingSoon>
          <ComingSoon>FAQs</ComingSoon>
          <ComingSoon>Shipping information</ComingSoon>
        </div>
        <div className="footer-column">
          <h2>Legal</h2>
          <ComingSoon>Privacy policy</ComingSoon>
          <ComingSoon>Terms and conditions</ComingSoon>
          <ComingSoon>Return policy</ComingSoon>
        </div>
      </div>
      <div className="market-footer__bottom content-width">
        <span>© {new Date().getFullYear()} PinkAnt</span>
        <span>Prices are shown in BDT or USD. Currencies are kept separate.</span>
        <span>More marketplace information will be published here.</span>
      </div>
    </footer>
  );
}
