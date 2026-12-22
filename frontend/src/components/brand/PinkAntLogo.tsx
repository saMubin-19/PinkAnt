import { useEffect, useState } from "react";

type PinkAntLogoProps = {
  compact?: boolean;
  tone?: "light" | "dark";
};

export function PinkAntLogo({ compact = false, tone = "light" }: PinkAntLogoProps) {
  const [reducedMotion, setReducedMotion] = useState(false);
  useEffect(() => {
    const preference = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    if (!preference) return;
    const update = () => setReducedMotion(preference.matches);
    update();
    preference.addEventListener?.("change", update);
    return () => preference.removeEventListener?.("change", update);
  }, []);

  const classes = [
    "pinkant-logo",
    compact ? "pinkant-logo--compact" : "",
    tone === "dark" ? "pinkant-logo--on-dark" : "",
    reducedMotion ? "pinkant-logo--reduced-motion" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <span className={classes} aria-label="PinkAnt">
      <span className="pinkant-logo__wordmark">PINKANT</span>
      <svg
        className="pinkant-logo__ant"
        viewBox="0 0 100 72"
        aria-hidden="true"
        focusable="false"
      >
        <g fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round">
          <path d="M45 31c-4-13-13-16-21-14-6 1-9 6-10 12" strokeWidth="2.6" />
          <path d="M51 31c3-13 11-18 19-17 6 1 9 4 11 9" strokeWidth="2.6" />
          <path d="M39 39 25 31 13 34" strokeWidth="2.8" />
          <path d="m40 43-15 2-11 9" strokeWidth="2.8" />
          <path d="m45 46-8 13-2 7" strokeWidth="2.8" />
          <path d="m57 38 14-7 12 3" strokeWidth="2.8" />
          <path d="m58 43 16 2 10 9" strokeWidth="2.8" />
          <path d="m55 46 8 13 2 7" strokeWidth="2.8" />
          <path d="M42 36c3-3 7-4 11-3m-10 6c3 2 7 2 11 0" strokeWidth="1.4" opacity=".62" />
        </g>
        <ellipse cx="28" cy="39" rx="12" ry="9" fill="currentColor" />
        <path d="M23 34c4-2 9-1 13 2" fill="none" stroke="var(--pa-rose)" strokeWidth="1.4" opacity=".8" />
        <ellipse cx="49" cy="40" rx="8" ry="7" fill="currentColor" />
        <circle cx="69" cy="39" r="9" fill="currentColor" />
        <circle cx="72" cy="36" r="1.2" fill="var(--pa-paper)" />
        <path d="m78 41 4 1m-7 5 3 2" fill="none" stroke="var(--pa-gold)" strokeLinecap="round" strokeWidth="1.5" />
        <circle cx="48" cy="40" r="1.2" fill="var(--pa-gold)" />
      </svg>
    </span>
  );
}
