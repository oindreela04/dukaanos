# DukaanOS REST API Contract (v1)

Base URL: `/api` (dev: Vite proxies `/api` → `http://localhost:8000`; prod: `VITE_API_BASE_URL` + `/api`).

## Conventions
- **Auth**: `Authorization: Bearer <token>` on every endpoint except `/api/auth/register`, `/api/auth/login`, `/api/health`.
- **Money**: every money field is a **decimal string with 2 places** in responses, e.g. `"500.00"`. Requests accept a string or number (`"500"`, `500`, `"42.5"`). Never use floats in the UI for sums; display what the server returns.
- **Quantities**: decimal strings, e.g. `"2"`, `"0.5"` (up to 3 decimal places).
- **Dates**: ISO-8601. `created_at` is UTC ISO datetime (`2026-12-24T10:15:00Z`). Report day boundaries use the shop's timezone `Asia/Kolkata`. Date params: `YYYY-MM-DD`; month params: `YYYY-MM`.
- **Errors**: `{"detail": "human readable message"}` (or FastAPI validation list for 422). Status codes: 400 bad business input, 401 not logged in, 404 not found / not in your shop, 409 conflict (duplicate), 422 validation, 502/503 AI service failure.
- **Idempotency**: `POST /sales`, `POST /payments`, `POST /expenses` accept an optional `Idempotency-Key` header (UUID). Retrying with the same key returns the original record (status 200 instead of 201) and never creates a duplicate.
- Languages: `"bn-IN" | "hi-IN" | "en-IN"`.

## Types
```ts
type Lang = "bn-IN" | "hi-IN" | "en-IN";
type Money = string; // "500.00"
interface Shop { id: number; name: string; owner_name: string; phone: string | null; address: string | null;
  preferred_language: Lang; voice_confirm_mode: "smart" | "always"; created_at: string; }
interface User { id: number; name: string; email: string; role: "owner" | "staff"; shop_id: number; }
interface AuthResponse { token: string; user: User; shop: Shop; }

interface Customer { id: number; name: string; phone: string | null; preferred_language: Lang | null; notes: string | null;
  outstanding: Money; created_at: string; updated_at: string; last_activity_at: string | null; }
interface LedgerEntry { type: "sale" | "payment"; id: number; amount: Money; date: string; note: string | null;
  invoice_no: string | null; sale_id: number | null; method: string | null; running_balance: Money; }
interface CustomerDetail extends Customer { total_purchases: Money; total_paid: Money; history: LedgerEntry[]; } // history newest first

interface Product { id: number; name: string; sku: string | null; unit: string; purchase_price: Money | null;
  selling_price: Money | null; stock_qty: string; low_stock_threshold: string; is_low_stock: boolean;
  created_at: string; updated_at: string; }
interface LowStockProduct extends Product { suggested_restock_qty: string; avg_daily_sales: string; }
interface InventoryMovement { id: number; product_id: number; product_name: string; delta_qty: string;
  reason: "initial" | "sale" | "restock" | "adjustment" | "sale_void"; sale_id: number | null; note: string | null;
  stock_after: string; created_at: string; }

interface SaleItem { id: number; product_id: number | null; item_name: string; quantity: string; unit: string | null;
  unit_price: Money; line_total: Money; }
interface Sale { id: number; invoice_no: string; customer_id: number | null; customer_name: string | null;
  total: Money; amount_paid: Money; due: Money; payment_method: "cash" | "upi" | "card" | "other";
  source: "manual" | "voice"; status: "completed" | "void"; note: string | null; created_at: string; item_count: number; }
interface SaleDetail extends Sale { items: SaleItem[]; customer_outstanding_after: Money | null; }
interface Receipt { shop: Shop; sale: SaleDetail; customer: Customer | null; }

interface Payment { id: number; customer_id: number | null; customer_name: string | null; sale_id: number | null;
  amount: Money; method: string; note: string | null; created_at: string; customer_outstanding_after: Money | null; }

interface Expense { id: number; category: string; amount: Money; expense_date: string; description: string | null; created_at: string; }
interface ExpenseSummary { period: "day" | "month"; start: string; end: string; total: Money; count: number;
  by_category: { category: string; total: Money; count: number }[]; }

interface DaySummary { date: string; revenue: Money; cash_received: Money; credit_given: Money; expenses: Money;
  estimated_gross_profit: Money; cost_coverage_pct: number; sales_count: number; }
interface RecentTxn { kind: "sale" | "payment" | "expense"; id: number; title: string; amount: Money; created_at: string;
  customer_name: string | null; status?: string; }
interface Dashboard { today: DaySummary; month: DaySummary; total_outstanding: Money; customers_with_dues: number;
  recent_transactions: RecentTxn[]; low_stock: LowStockProduct[]; }
interface TrendPoint { date: string; revenue: Money; expenses: Money; cash_received: Money; estimated_gross_profit: Money; }
interface MonthlyReport extends DaySummary { month: string; daily: TrendPoint[]; top_products: ProductPerf[]; expense_by_category: {category:string; total:Money}[]; }
interface ProductPerf { product_id: number | null; name: string; qty_sold: string; revenue: Money;
  estimated_gross_profit: Money | null; }
interface OutstandingReport { total: Money; customers: { id: number; name: string; phone: string | null; outstanding: Money; last_activity_at: string | null }[]; }

interface Reminder { id: number; customer_id: number; customer_name: string; customer_phone: string | null;
  language: Lang; message: string; amount: Money; status: "draft" | "approved" | "sent_manually";
  whatsapp_url: string | null; sms_url: string | null; created_at: string; approved_at: string | null; }
```

## Endpoints

### Health / system
- `GET /api/health` → `{status:"ok"}`
- `GET /api/system/status` → `{ sarvam_configured: boolean, stt_model: string, llm_model: string, tts_model: string, messaging_configured: false }`

### Auth
- `POST /api/auth/register` `{shop_name, owner_name, email, password(min 8), phone?, preferred_language?}` → 201 `AuthResponse` (409 if email exists)
- `POST /api/auth/login` `{email, password}` → `AuthResponse` (401 bad credentials)
- `POST /api/auth/logout` → 204
- `GET /api/auth/me` → `{user: User, shop: Shop}`
- `PATCH /api/shop` `{name?, owner_name?, phone?, address?, preferred_language?, voice_confirm_mode?}` → `Shop`

### Customers
- `POST /api/customers` `{name, phone?, preferred_language?, notes?}` → 201 `Customer` (409 if same name exists)
- `GET /api/customers?q=&only_due=false` → `Customer[]` (sorted by outstanding desc, then name)
- `GET /api/customers/{id}` → `CustomerDetail`
- `PATCH /api/customers/{id}` `{name?, phone?, preferred_language?, notes?}` → `Customer`
- `GET /api/customers/{id}/balance` → `{customer_id, name, outstanding: Money}`

### Sales
- `POST /api/sales` → 201 `SaleDetail`
  ```json
  {"customer_id": 1, "customer_name": "Rahul", "items": [{"product_id": 3, "name": "Rice 1kg", "quantity": "2", "unit_price": "50"}],
   "amount_paid": "100", "payment_method": "cash", "note": null}
  ```
  - `customer_id` OR `customer_name` (creates customer if new) OR neither (walk-in). Items: at least one; `unit_price` optional when `product_id` has a selling price. Total is computed by the server.
  - `amount_paid` defaults to the full total. `amount_paid > total` → 400. `amount_paid < total` without a customer → 400.
  - Stock is decreased for items with `product_id` (400 if stock would go negative? No: allowed, but product shows as low stock).
- `GET /api/sales?date_from=&date_to=&customer_id=&limit=50&offset=0` → `{items: Sale[], total_count: number}`
- `GET /api/sales/{id}` → `SaleDetail`
- `POST /api/sales/{id}/void` → `SaleDetail` (status void, stock restored, payment taken at sale reversed)
- `GET /api/sales/{id}/receipt` → `Receipt`

### Payments (udhaar collection)
- `POST /api/payments` `{customer_id, amount, method?: "cash"|"upi"|"card"|"other", note?}` → 201 `Payment`
- `GET /api/payments?customer_id=&limit=50` → `Payment[]`

### Inventory
- `POST /api/products` `{name, sku?, unit?="pcs", purchase_price?, selling_price?, stock_qty?="0", low_stock_threshold?="5"}` → 201 `Product`
- `GET /api/products?q=&low_stock=false` → `Product[]`
- `GET /api/products/low-stock` → `LowStockProduct[]`
- `GET /api/products/{id}` → `Product`
- `PATCH /api/products/{id}` `{name?, sku?, unit?, purchase_price?, selling_price?, low_stock_threshold?}` → `Product`
- `POST /api/products/{id}/stock` `{change_type: "restock"|"adjustment"|"set", quantity, note?}` → `Product`
  (restock: +qty; adjustment: signed qty e.g. "-2"; set: absolute count)
- `GET /api/inventory/movements?product_id=&limit=50` → `InventoryMovement[]`

### Expenses
- `POST /api/expenses` `{category, amount, expense_date?: "YYYY-MM-DD", description?}` → 201 `Expense`
- `GET /api/expenses?date_from=&date_to=&category=` → `Expense[]`
- `DELETE /api/expenses/{id}` → 204
- `GET /api/expenses/summary?period=day|month&date=YYYY-MM-DD` → `ExpenseSummary`
- Suggested categories: `rent, electricity, salary, transport, purchase, maintenance, tea_snacks, other` (free text allowed)

### Reports
- `GET /api/reports/dashboard` → `Dashboard`
- `GET /api/reports/daily?date=YYYY-MM-DD` → `DaySummary & {top_products: ProductPerf[], expense_by_category: [...]}`
- `GET /api/reports/monthly?month=YYYY-MM` → `MonthlyReport`
- `GET /api/reports/trends?days=7|30|90` → `TrendPoint[]` (one per day, oldest first, zero-filled)
- `GET /api/reports/sales?date_from=&date_to=` → `{total_revenue, total_cash_received, total_credit_given, sales_count, series: TrendPoint[]}`
- `GET /api/reports/expenses?date_from=&date_to=` → `ExpenseSummary`-like `{total, count, by_category}`
- `GET /api/reports/outstanding` → `OutstandingReport`
- `GET /api/reports/products?date_from=&date_to=&limit=10` → `ProductPerf[]`

Definitions (shown in UI tooltips): **Revenue** = total of completed sales. **Cash received** = all payments received (at sale + udhaar collections). **Credit given** = revenue not paid at time of sale. **Estimated gross profit** = Σ(line_total − qty × purchase_price) only for items whose product has a purchase price; `cost_coverage_pct` = % of revenue that had cost info. Never call revenue "profit".

### Payment reminders (approval required; NO automatic sending)
- `POST /api/reminders/draft` `{customer_id, language?}` → 201 `Reminder` (status draft; message built from real outstanding)
- `GET /api/reminders?status=` → `Reminder[]`
- `PATCH /api/reminders/{id}` `{message}` → `Reminder` (only drafts)
- `POST /api/reminders/{id}/approve` → `Reminder` (status approved; returns `whatsapp_url`/`sms_url` the shopkeeper opens to send it themselves)
- `POST /api/reminders/{id}/mark-sent` → `Reminder` (status sent_manually — shopkeeper confirms they sent it)
- `DELETE /api/reminders/{id}` → 204
- UI must never say "sent" automatically; say "Approved — open WhatsApp to send".

### Voice agent
- `POST /api/voice/turn` (multipart/form-data)
  fields: `audio` (file, webm/ogg/wav/mp3/m4a, ≤30 s, ≤5 MB) **or** `text` (string); `client_request_id` (UUID, required, new per user turn — reuse it only when retrying the same turn); `conversation_id?` (int); `language` = `"auto"|"bn-IN"|"hi-IN"|"en-IN"`; `speak` = `"true"|"false"`.
  → `VoiceTurnResponse`
- `POST /api/voice/confirm` (JSON) `{conversation_id, decision: "confirm"|"cancel", client_request_id, speak?: true}` → `VoiceTurnResponse`
- `GET /api/voice/conversations` → `{id, language, created_at, updated_at, last_message: string|null}[]`
- `GET /api/voice/conversations/{id}` → `{id, language, pending_action: PendingAction|null, messages: ConversationMessage[]}`
- `POST /api/voice/tts` `{text, language}` → `{audio_base64, mime: "audio/wav"}`

```ts
type TurnStatus = "completed" | "answered" | "needs_confirmation" | "clarification" | "cancelled" | "error";
interface PendingAction { intent: string; summary: string; reasons: string[]; expires_at: string; }
interface VoiceTurnResponse {
  conversation_id: number; message_id: number; status: TurnStatus;
  transcript: string | null;          // what the shopkeeper said (STT) or typed
  language: Lang;                     // language used for the reply
  intent: string | null;              // add_sale | record_payment | add_customer | get_customer_balance | update_inventory |
                                      // check_inventory | record_expense | get_daily_report | get_monthly_report |
                                      // get_product_performance | unknown_intent | confirm | cancel
  intent_args: Record<string, unknown> | null;
  reply_text: string;                 // assistant reply (always present)
  audio_base64: string | null; audio_mime: "audio/wav"; tts_error: string | null;
  result: Record<string, unknown> | null;  // structured DB result, e.g. {sale: SaleDetail, customer: {...}, outstanding: "300.00"}
  pending_action: PendingAction | null;
  error: { kind: "not_configured"|"auth"|"credits"|"rate_limited"|"network"|"unavailable"|"bad_request"|"bad_response"|"empty_transcript"|"bad_audio"; message: string } | null;
  timings: { stt_ms: number | null; llm_ms: number | null; tts_ms: number | null };
}
interface ConversationMessage { id: number; role: "user" | "assistant"; text: string; language: Lang | null;
  intent: string | null; status: string | null; result: Record<string, unknown> | null; created_at: string; }
```
