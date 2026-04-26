export const DEFAULT_TIME_ZONE =
  process.env.NEXT_PUBLIC_SCOUTSCHOLAR_TIME_ZONE ||
  process.env.SCOUTSCHOLAR_TIME_ZONE ||
  "America/Los_Angeles";

export function formatCurrency(amount: number | string | null | undefined): string {
  if (amount === null || amount === undefined) return "—";
  const numeric = typeof amount === "string" ? Number(amount) : amount;
  if (!Number.isFinite(numeric) || numeric <= 0) return "—";
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(numeric);
}

function parseDateInput(input: string): Date {
  if (/^\d{4}-\d{2}-\d{2}$/.test(input)) {
    return new Date(`${input}T12:00:00Z`);
  }
  return new Date(input);
}

function localDateKey(input: Date | string, timeZone = DEFAULT_TIME_ZONE): string {
  const date = typeof input === "string" ? parseDateInput(input) : input;
  return new Intl.DateTimeFormat("en-CA", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(date);
}

export function formatDateLabel(dateStr: string | null, timeZone = DEFAULT_TIME_ZONE): string {
  if (!dateStr) return "—";
  const date = parseDateInput(dateStr);
  if (Number.isNaN(date.getTime())) return "—";

  const now = new Date();
  const todayKey = localDateKey(now, timeZone);
  const targetKey = localDateKey(date, timeZone);

  if (todayKey === targetKey) return "Today";

  const tomorrow = new Date(now);
  tomorrow.setDate(now.getDate() + 1);
  if (localDateKey(tomorrow, timeZone) === targetKey) return "Tomorrow";

  const diffDays = Math.round((date.getTime() - now.getTime()) / (24 * 60 * 60 * 1000));
  if (diffDays < 0) return "Expired";
  if (diffDays <= 7) return `${diffDays} days`;

  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone,
  }).format(date);
}

export function formatPercent(value: number | string | null | undefined): string {
  if (value === null || value === undefined) return "—";
  const numeric = typeof value === "string" ? Number(value) : value;
  if (!Number.isFinite(numeric)) return "—";
  return `${(numeric * 100).toFixed(1)}%`;
}

export function formatRelativeAge(createdAt: string, nowIso = new Date().toISOString()): string {
  const created = new Date(createdAt);
  const now = new Date(nowIso);
  const diffMs = now.getTime() - created.getTime();
  if (diffMs <= 0) return "just now";

  const minutes = Math.floor(diffMs / 60000);
  if (minutes < 60) return `${minutes}m ago`;

  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;

  const days = Math.floor(hours / 24);
  return `${days}d ago`;
}

export function formatCount(value: number | string | null | undefined): string {
  if (value === null || value === undefined) return "0";
  const numeric = typeof value === "string" ? Number(value) : value;
  return Number.isFinite(numeric) ? new Intl.NumberFormat("en-US").format(numeric) : "0";
}

export function formatConfidence(value: number | string | null | undefined): string {
  if (value === null || value === undefined) return "—";
  const numeric = typeof value === "string" ? Number(value) : value;
  if (!Number.isFinite(numeric)) return "—";
  return `${Math.round(numeric * 100)}%`;
}
