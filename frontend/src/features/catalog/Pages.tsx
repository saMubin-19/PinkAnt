import { Link, useSearchParams } from "react-router";

export function HomePage() {
  return (
    <div className="home-page">
      <section className="home-hero content-width">
        <div className="home-hero__copy">
          <p className="eyebrow">A marketplace with a point of view</p>
          <h1 className="display-heading">Find the things that feel like you.</h1>
          <p className="body-copy">
            Explore useful discoveries from independent sellers, with clear prices and thoughtful tools to make choosing easier.
          </p>
          <div className="home-hero__actions">
            <Link className="button-primary" to="/products">Explore the marketplace</Link>
            <Link className="button-secondary" to="/assistant">Find by budget</Link>
          </div>
        </div>
        <aside className="home-hero__note" aria-label="PinkAnt shopping assistant">
          <span className="home-hero__number" aria-hidden="true">01</span>
          <p className="eyebrow">A more considered search</p>
          <h2>Know what matters before you choose.</h2>
          <p>Set a budget, compare product details and keep BDT and USD purchases separate.</p>
          <Link to="/assistant" aria-label="Explore the Smart Shopping Assistant">Meet the Shopping Assistant <span aria-hidden="true">↗</span></Link>
        </aside>
      </section>
      <section className="home-principles content-width" aria-label="PinkAnt marketplace principles">
        <div>
          <p className="eyebrow">Shop with clarity</p>
          <h2>Every detail has a place.</h2>
        </div>
        <p className="body-copy">Browse by category, compare ratings and availability, and see the price in its original currency.</p>
        <Link className="text-link" to="/products">Explore products <span aria-hidden="true">→</span></Link>
      </section>
    </div>
  );
}

export function ProductListingPage() {
  const [params] = useSearchParams();
  const query = params.get("q");
  return (
    <section className="foundation-page content-width">
      <p className="eyebrow">The PinkAnt marketplace</p>
      <h1 className="page-heading">{query ? `Results for “${query}”` : "Discover products"}</h1>
      <p className="body-copy">The catalog view will connect to the live product search, category, rating and currency filters.</p>
      <div className="foundation-page__rule" />
      <p className="foundation-page__status">Product results and filters are being added in the catalog implementation checkpoint.</p>
    </section>
  );
}

export function ProductDetailPage() {
  return <FoundationPage eyebrow="Product details" title="A closer look" copy="Product images, current price, seller information, rating and stock will be loaded from the public catalog endpoint." />;
}

export function CategoryPage() {
  return <FoundationPage eyebrow="Explore by category" title="Find your corner of the marketplace" copy="Active categories and their products will be connected to the existing category and catalog endpoints." />;
}

export function AssistantPage() {
  return <FoundationPage eyebrow="Smart Shopping Assistant" title="A better way to narrow the choice" copy="The assistant will help set a budget, compare products and discover available alternatives using the rule-based backend service." />;
}

export function FoundationPage({ eyebrow, title, copy }: { eyebrow: string; title: string; copy: string }) {
  return (
    <section className="foundation-page content-width">
      <p className="eyebrow">{eyebrow}</p>
      <h1 className="page-heading">{title}</h1>
      <p className="body-copy">{copy}</p>
      <div className="foundation-page__rule" />
      <p className="foundation-page__status">This route and shared layout are ready for its feature checkpoint.</p>
    </section>
  );
}
