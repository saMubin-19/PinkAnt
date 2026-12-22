import type { ReactNode } from "react";

export function FeedbackMessage({ tone, children }: { tone: "error" | "info"; children: ReactNode }) {
  return <p className={tone === "error" ? "error-message" : "info-message"} role={tone === "error" ? "alert" : "status"}>{children}</p>;
}
