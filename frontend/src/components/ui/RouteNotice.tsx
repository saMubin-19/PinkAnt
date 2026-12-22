import type { ReactNode } from "react";

type RouteNoticeProps = {
  title: string;
  children?: ReactNode;
  action?: ReactNode;
};

export function RouteNotice({ title, children, action }: RouteNoticeProps) {
  return (
    <section className="route-notice" aria-live="polite">
      <p className="eyebrow">PinkAnt</p>
      <h1>{title}</h1>
      {children && <div className="body-copy">{children}</div>}
      {action && <div className="route-notice__action">{action}</div>}
    </section>
  );
}
