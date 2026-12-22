type StatusTone = "neutral" | "positive" | "pending" | "alert";

export function StatusIndicator({ label, tone = "neutral" }: { label: string; tone?: StatusTone }) {
  return <span className={`status-indicator status-indicator--${tone}`}>{label}</span>;
}
