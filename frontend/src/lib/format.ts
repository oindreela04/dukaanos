/**
 * Exact string-based Indian Rupee formatting without floating-point arithmetic.
 */
export function formatINR(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "₹0";
  const raw = String(value).trim();
  const neg = raw.startsWith("-");
  const clean = neg ? raw.slice(1) : raw;
  const [intPartRaw, decPart] = clean.split(".");
  const intPart = (intPartRaw || "0").replace(/^0+(?=\d)/, "");
  let grouped = intPart;
  if (intPart.length > 3) {
    const tail = intPart.slice(-3);
    const head = intPart.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ",");
    grouped = `${head},${tail}`;
  }
  const suffix = decPart && decPart !== "00" ? `.${decPart.slice(0, 2).padEnd(2, "0")}` : "";
  return `${neg ? "-" : ""}₹${grouped}${suffix}`;
}

/** Parse a rupee input string into integer paise for safe live UI preview. */
export function strToPaise(val: string): number {
  const clean = val.replace(/[₹,\s]/g, "");
  if (!clean || !/^\d+(\.\d{0,2})?$/.test(clean)) return 0;
  const [r, p = ""] = clean.split(".");
  return parseInt(r, 10) * 100 + parseInt(p.padEnd(2, "0").slice(0, 2), 10);
}

export function paiseToMoneyStr(paise: number): string {
  const neg = paise < 0;
  const abs = Math.abs(Math.round(paise));
  const r = Math.floor(abs / 100);
  const p = abs % 100;
  return `${neg ? "-" : ""}${r}.${String(p).padStart(2, "0")}`;
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
}

export function todayISO(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function currentMonthISO(): string {
  return todayISO().slice(0, 7);
}
