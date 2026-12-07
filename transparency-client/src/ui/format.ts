// Единые форматы сумм и дат — один источник правды для панелей.
export function formatMoney(v: number): string {
  if (v >= 1e9) return `${(v / 1e9).toFixed(2)} млрд ₽`;
  if (v >= 1e6) return `${(v / 1e6).toFixed(1)} млн ₽`;
  if (v >= 1e3) return `${(v / 1e3).toFixed(0)} тыс. ₽`;
  return `${v.toFixed(0)} ₽`;
}

export function formatDate(value: string): string {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString("ru-RU");
}

export function formatDateTime(value: string): string {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("ru-RU");
}
