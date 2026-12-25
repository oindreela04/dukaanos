export type Lang = "bn-IN" | "hi-IN" | "en-IN";
export type Money = string;

export interface SystemStatus {
  sarvam_configured: boolean;
  stt_model: string;
  prism_model?: string;
  llm_model: string;
  tts_model: string;
  messaging_configured: boolean;
}

export interface Shop {
  id: number;
  name: string;
  owner_name: string;
  phone: string | null;
  address: string | null;
  preferred_language: Lang;
  voice_confirm_mode: "smart" | "always";
  created_at: string;
}

export interface User {
  id: number;
  name: string;
  email: string;
  role: "owner" | "staff";
  shop_id: number;
}

export interface AuthResponse {
  token: string;
  user: User;
  shop: Shop;
}

export interface Customer {
  id: number;
  name: string;
  phone: string | null;
  preferred_language: Lang | null;
  notes: string | null;
  outstanding: Money;
  created_at: string;
  updated_at: string;
  last_activity_at: string | null;
}

export interface LedgerEntry {
  type: "sale" | "payment";
  id: number;
  amount: Money;
  date: string;
  note: string | null;
  invoice_no: string | null;
  sale_id: number | null;
  method: string | null;
  running_balance: Money;
}

export interface CustomerDetail extends Customer {
  total_purchases: Money;
  total_paid: Money;
  history: LedgerEntry[];
}

export interface Product {
  id: number;
  name: string;
  sku: string | null;
  unit: string;
  purchase_price: Money | null;
  selling_price: Money | null;
  stock_qty: string;
  low_stock_threshold: string;
  is_low_stock: boolean;
  created_at: string;
  updated_at: string;
}

export interface LowStockProduct extends Product {
  suggested_restock_qty: string;
  avg_daily_sales: string;
}

export interface InventoryMovement {
  id: number;
  product_id: number;
  product_name: string;
  delta_qty: string;
  reason: "initial" | "sale" | "restock" | "adjustment" | "sale_void";
  sale_id: number | null;
  note: string | null;
  stock_after: string;
  created_at: string;
}

export interface SaleItem {
  id: number;
  product_id: number | null;
  item_name: string;
  quantity: string;
  unit: string | null;
  unit_price: Money;
  line_total: Money;
}

export interface Sale {
  id: number;
  invoice_no: string;
  customer_id: number | null;
  customer_name: string | null;
  subtotal?: Money;
  discount?: Money;
  total: Money;
  amount_paid: Money;
  due: Money;
  payment_method: "cash" | "upi" | "card" | "other";
  source: "manual" | "voice";
  status: "completed" | "void";
  note: string | null;
  created_at: string;
  item_count: number;
}

export interface SaleDetail extends Sale {
  items: SaleItem[];
  customer_outstanding_after: Money | null;
}

export interface Receipt {
  shop: Shop;
  sale: SaleDetail;
  customer: Customer | null;
}

export interface Payment {
  id: number;
  customer_id: number | null;
  customer_name: string | null;
  sale_id: number | null;
  amount: Money;
  method: string;
  note: string | null;
  created_at: string;
  customer_outstanding_after: Money | null;
}

export interface Expense {
  id: number;
  category: string;
  amount: Money;
  expense_date: string;
  description: string | null;
  created_at: string;
}

export interface ExpenseSummary {
  period: "day" | "month";
  start: string;
  end: string;
  total: Money;
  count: number;
  by_category: { category: string; total: Money; count: number }[];
}

export interface DaySummary {
  date: string;
  revenue: Money;
  cash_received: Money;
  credit_given: Money;
  expenses: Money;
  estimated_gross_profit: Money;
  cost_coverage_pct: number;
  sales_count: number;
}

export interface RecentTxn {
  kind: "sale" | "payment" | "expense";
  id: number;
  title: string;
  amount: Money;
  created_at: string;
  customer_name: string | null;
  status?: string;
}

export interface Dashboard {
  today: DaySummary;
  month: DaySummary;
  total_outstanding: Money;
  customers_with_dues: number;
  total_customers: number;
  total_products: number;
  recent_transactions: RecentTxn[];
  low_stock: LowStockProduct[];
}

export interface TrendPoint {
  date: string;
  revenue: Money;
  expenses: Money;
  cash_received: Money;
  estimated_gross_profit: Money;
}

export interface ProductPerf {
  product_id: number | null;
  name: string;
  qty_sold: string;
  revenue: Money;
  estimated_gross_profit: Money | null;
}

export interface MonthlyReport extends DaySummary {
  month: string;
  daily: TrendPoint[];
  top_products: ProductPerf[];
  expense_by_category: { category: string; total: Money }[];
}

export interface DailyReport extends DaySummary {
  top_products: ProductPerf[];
  expense_by_category: { category: string; total: Money }[];
}

export interface OutstandingReport {
  total: Money;
  customers: {
    id: number;
    name: string;
    phone: string | null;
    outstanding: Money;
    last_activity_at: string | null;
  }[];
}

export interface Reminder {
  id: number;
  customer_id: number;
  customer_name: string;
  customer_phone: string | null;
  language: Lang;
  message: string;
  amount: Money;
  status: "draft" | "approved" | "sent_manually";
  whatsapp_url: string | null;
  sms_url: string | null;
  created_at: string;
  approved_at: string | null;
}

export type TurnStatus =
  | "completed"
  | "needs_confirmation"
  | "needs_clarification"
  | "cancelled"
  | "failed"
  | "unsupported_language";

export interface VoiceConfirmation {
  id: string;
  intent: string;
  expires_at: string;
}

export interface VoiceToolOutcome {
  name: string;
  ok: boolean;
  duplicate: boolean;
  data: Record<string, unknown> | null;
  error: { code: string; message: string; details?: Record<string, unknown> } | null;
}

export interface VoiceTurnResponse {
  conversation_id: string;
  turn_id: string;
  shop_id: string;
  status: TurnStatus;
  transcript: string;
  input_mode: "audio" | "text";
  detected_language: string | null;
  language_source: string | null;
  response_language: Lang;
  intent: string | null;
  confidence: number | null;
  missing_fields: string[];
  clarification_code: string | null;
  requires_confirmation: boolean;
  confirmation: VoiceConfirmation | null;
  reply_text: string;
  reply_audio_base64: string | null;
  reply_audio_mime: string | null;
  tool: VoiceToolOutcome | null;
  duplicate_request: boolean;
  warnings: string[];
  error: { code: string; message: string; retryable: boolean } | null;
  timings_ms: Record<string, number>;
}

export interface VoiceSnapshotTurn {
  role: "user" | "assistant";
  text: string;
  ts: string;
  language: string | null;
  intent: string | null;
  status: string | null;
}

export interface VoiceConversationSnapshot {
  conversation_id: string;
  shop_id: string;
  language: string;
  turn_counter: number;
  pending: {
    id: string;
    intent: string;
    tool: string;
    arguments: Record<string, unknown>;
    expires_at: string;
  } | null;
  draft: { intent: string; missing: string[]; attempts: number } | null;
  turns: VoiceSnapshotTurn[];
  updated_at: string;
}

