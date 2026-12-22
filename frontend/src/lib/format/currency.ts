export type CurrencyCode = "BDT" | "USD";

export function formatMoney(amount: number | string, currency: CurrencyCode): string {
  const numericAmount = typeof amount === "string" ? Number(amount) : amount;
  if (!Number.isFinite(numericAmount)) return `${currency} —`;

  const locale = currency === "BDT" ? "en-BD" : "en-US";
  const formatted = new Intl.NumberFormat(locale, {
    style: "currency",
    currency,
    currencyDisplay: "code",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(numericAmount);
  return formatted;
}
