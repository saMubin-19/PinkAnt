import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { PinkAntLogo } from "./PinkAntLogo";

describe("PinkAntLogo", () => {
  it("keeps the wordmark readable and includes its scalable decorative ant", () => {
    const { container } = render(<PinkAntLogo />);
    expect(screen.getByText("PINKANT")).toBeInTheDocument();
    expect(container.querySelector("svg.pinkant-logo__ant")).toHaveAttribute("aria-hidden", "true");
    expect(container.querySelector("svg.pinkant-logo__ant")).toHaveAttribute("viewBox", "0 0 100 72");
  });

  it("supports compact sizing and dark backgrounds", () => {
    const { container } = render(<PinkAntLogo compact tone="dark" />);
    expect(container.firstChild).toHaveClass("pinkant-logo--compact", "pinkant-logo--on-dark");
  });

  it("keeps a static mascot fallback for reduced-motion preferences", () => {
    vi.stubGlobal("matchMedia", vi.fn().mockReturnValue({
      matches: true,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }));
    const { container } = render(<PinkAntLogo />);
    expect(container.firstChild).toHaveClass("pinkant-logo--reduced-motion");
    expect(container.querySelector("svg.pinkant-logo__ant")).toBeInTheDocument();
  });
});
