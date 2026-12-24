import type {
  AuthResponse,
  Customer,
  CustomerDetail,
  DailyReport,
  Dashboard,
  Expense,
  ExpenseSummary,
  InventoryMovement,
  Lang,
  LowStockProduct,
  MonthlyReport,
  OutstandingReport,
  Payment,
  Product,
  ProductPerf,
  Receipt,
  Reminder,
  Sale,
  SaleDetail,
  Shop,
  SystemStatus,
  TrendPoint,
  User,
  VoiceConversationSnapshot,
  VoiceTurnResponse,
} from "../types";

const BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
const TOKEN_KEY = "dukaanos_token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}
export function setToken(t: string | null) {
  if (t) localStorage.setItem(TOKEN_KEY, t);
  else localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function req<T>(
  path: string,
  opts: RequestInit & { idempotencyKey?: string } = {}
): Promise<T> {
  const headers = new Headers(opts.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (opts.idempotencyKey) headers.set("Idempotency-Key", opts.idempotencyKey);
  if (opts.body && !(opts.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let res: Response;
  try {
    res = await fetch(`${BASE}/api${path}`, { ...opts, headers });
  } catch {
    throw new ApiError("Cannot reach DukaanOS server. Check that the backend is running.", 0);
  }

  if (res.status === 401 && !path.startsWith("/auth/")) {
    setToken(null);
    window.dispatchEvent(new Event("dukaanos:unauthorized"));
  }
  if (res.status === 204) return undefined as T;

  const text = await res.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = text;
  }
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    if (data && typeof data === "object" && "detail" in data) {
      const d = (data as { detail: unknown }).detail;
      if (typeof d === "string") msg = d;
      else if (Array.isArray(d) && d[0]?.msg) msg = d[0].msg;
    }
    throw new ApiError(msg, res.status);
  }
  return data as T;
}

export const api = {
  // System
  systemStatus: () => req<SystemStatus>("/system/status"),

  // Auth & Shop
  register: (body: {
    shop_name: string;
    owner_name: string;
    email: string;
    password: string;
    phone?: string;
    preferred_language?: Lang;
  }) => req<AuthResponse>("/auth/register", { method: "POST", body: JSON.stringify(body) }),
  login: (email: string, password: string) =>
    req<AuthResponse>("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  logout: () => req<void>("/auth/logout", { method: "POST" }),
  me: () => req<{ user: User; shop: Shop }>("/auth/me"),
  updateShop: (body: Partial<Shop>) =>
    req<Shop>("/shop", { method: "PATCH", body: JSON.stringify(body) }),

  // Customers
  listCustomers: (q = "", onlyDue = false) =>
    req<Customer[]>(`/customers?q=${encodeURIComponent(q)}&only_due=${onlyDue}`),
  createCustomer: (body: { name: string; phone?: string; preferred_language?: Lang | null; notes?: string }) =>
    req<Customer>("/customers", { method: "POST", body: JSON.stringify(body) }),
  getCustomer: (id: number) => req<CustomerDetail>(`/customers/${id}`),
  updateCustomer: (id: number, body: Partial<Customer>) =>
    req<Customer>(`/customers/${id}`, { method: "PATCH", body: JSON.stringify(body) }),

  // Sales & Payments
  createSale: (
    body: {
      customer_id?: number | null;
      customer_name?: string | null;
      items: { product_id?: number | null; name?: string; quantity: string; unit?: string | null; unit_price?: string }[];
      discount?: string;
      amount_paid?: string;
      payment_method: string;
      note?: string;
    },
    idempotencyKey: string
  ) => req<SaleDetail>("/sales", { method: "POST", body: JSON.stringify(body), idempotencyKey }),
  listSales: (params: { date_from?: string; date_to?: string; customer_id?: number; limit?: number } = {}) => {
    const sp = new URLSearchParams();
    if (params.date_from) sp.set("date_from", params.date_from);
    if (params.date_to) sp.set("date_to", params.date_to);
    if (params.customer_id) sp.set("customer_id", String(params.customer_id));
    if (params.limit) sp.set("limit", String(params.limit));
    return req<{ items: Sale[]; total_count: number }>(`/sales?${sp}`);
  },
  getSale: (id: number) => req<SaleDetail>(`/sales/${id}`),
  voidSale: (id: number) => req<SaleDetail>(`/sales/${id}/void`, { method: "POST" }),
  getReceipt: (id: number) => req<Receipt>(`/sales/${id}/receipt`),
  recordPayment: (
    body: { customer_id: number; amount: string; method: string; note?: string },
    idempotencyKey: string
  ) => req<Payment>("/payments", { method: "POST", body: JSON.stringify(body), idempotencyKey }),

  // Inventory
  listProducts: (q = "", lowStock = false) =>
    req<Product[]>(`/products?q=${encodeURIComponent(q)}&low_stock=${lowStock}`),
  lowStockProducts: () => req<LowStockProduct[]>("/products/low-stock"),
  createProduct: (body: {
    name: string;
    sku?: string;
    unit?: string;
    purchase_price?: string;
    selling_price?: string;
    stock_qty?: string;
    low_stock_threshold?: string;
  }) => req<Product>("/products", { method: "POST", body: JSON.stringify(body) }),
  updateProduct: (id: number, body: Record<string, unknown>) =>
    req<Product>(`/products/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  updateStock: (id: number, body: { change_type: "restock" | "adjustment" | "set"; quantity: string; note?: string }) =>
    req<Product>(`/products/${id}/stock`, { method: "POST", body: JSON.stringify(body) }),
  listMovements: (productId?: number) =>
    req<InventoryMovement[]>(`/inventory/movements${productId ? `?product_id=${productId}` : ""}`),

  // Expenses
  createExpense: (
    body: { category: string; amount: string; expense_date?: string; description?: string },
    idempotencyKey: string
  ) => req<Expense>("/expenses", { method: "POST", body: JSON.stringify(body), idempotencyKey }),
  listExpenses: (params: { date_from?: string; date_to?: string; category?: string } = {}) => {
    const sp = new URLSearchParams();
    if (params.date_from) sp.set("date_from", params.date_from);
    if (params.date_to) sp.set("date_to", params.date_to);
    if (params.category) sp.set("category", params.category);
    return req<Expense[]>(`/expenses?${sp}`);
  },
  deleteExpense: (id: number) => req<void>(`/expenses/${id}`, { method: "DELETE" }),
  expenseSummary: (period: "day" | "month", date?: string) =>
    req<ExpenseSummary>(`/expenses/summary?period=${period}${date ? `&date=${date}` : ""}`),

  // Reports
  dashboard: () => req<Dashboard>("/reports/dashboard"),
  dailyReport: (date?: string) => req<DailyReport>(`/reports/daily${date ? `?date=${date}` : ""}`),
  monthlyReport: (month?: string) => req<MonthlyReport>(`/reports/monthly${month ? `?month=${month}` : ""}`),
  trends: (days = 7) => req<TrendPoint[]>(`/reports/trends?days=${days}`),
  outstandingReport: () => req<OutstandingReport>("/reports/outstanding"),
  productPerformance: (limit = 10) => req<ProductPerf[]>(`/reports/products?limit=${limit}`),

  // Reminders
  draftReminder: (customer_id: number, language?: Lang) =>
    req<Reminder>("/reminders/draft", { method: "POST", body: JSON.stringify({ customer_id, language }) }),
  listReminders: () => req<Reminder[]>("/reminders"),
  updateReminder: (id: number, message: string) =>
    req<Reminder>(`/reminders/${id}`, { method: "PATCH", body: JSON.stringify({ message }) }),
  approveReminder: (id: number) => req<Reminder>(`/reminders/${id}/approve`, { method: "POST" }),
  markReminderSent: (id: number) => req<Reminder>(`/reminders/${id}/mark-sent`, { method: "POST" }),
  deleteReminder: (id: number) => req<void>(`/reminders/${id}`, { method: "DELETE" }),

  // Voice (embedded Voice Intelligence Engine at /api/v1)
  voiceTurn: (fd: FormData) => req<VoiceTurnResponse>("/v1/voice/turn", { method: "POST", body: fd }),
  voiceTextTurn: (body: {
    text: string;
    conversation_id?: string | null;
    request_id?: string | null;
    language_hint?: string | null;
    speak?: boolean;
  }) => req<VoiceTurnResponse>("/v1/text/turn", { method: "POST", body: JSON.stringify(body) }),
  voiceConfirm: (body: {
    conversation_id: string;
    confirmation_id: string;
    decision: "confirm" | "cancel";
    speak?: boolean;
  }) => req<VoiceTurnResponse>("/v1/confirm", { method: "POST", body: JSON.stringify(body) }),
  getConversation: (id: string) => req<VoiceConversationSnapshot>(`/v1/conversations/${encodeURIComponent(id)}`),
  deleteConversation: (id: string) => req<{ deleted: boolean }>(`/v1/conversations/${encodeURIComponent(id)}`, { method: "DELETE" }),
};
