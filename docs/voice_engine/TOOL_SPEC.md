# DukaanOS tool specification

> Generated from `app/tools/registry.py` by `scripts/export_tool_spec.py`. Do not edit by hand.

Every business action is a tool with a Pydantic input model. The language model never calls a tool
directly: it extracts a structured intent, the pipeline validates it, asks for confirmation when the
tool writes, and only then calls the backend. A tool result is the only thing that can make the agent
say an entry was saved.

## Result envelope

The executor returns a `ToolResult`:

```json
{ "ok": true, "tool": "add_sale", "data": { "...": "..." }, "duplicate": false, "error": null }
```

```json
{ "ok": false, "tool": "add_sale", "data": null, "duplicate": false,
  "error": { "code": "INSUFFICIENT_STOCK", "message": "Only 5 kg of Chini in stock.", "retryable": false,
             "details": { "product_name": "Chini", "available": "5", "requested": "10", "unit": "kg" } } }
```

The HTTP API exposes the same object as `tool` in `TurnResponse` (`name`, `ok`, `duplicate`, `data`, `error`).

## Summary

| # | Tool | Intent | Confirmation | Read-only | Required fields |
|---|---|---|---|---|---|
| 1 | `add_sale` | `add_sale` | yes | no | `total_amount`, `payment_received` |
| 2 | `record_payment` | `record_payment` | yes | no | `customer_name`, `amount` |
| 3 | `add_customer` | `add_customer` | yes | no | `name` |
| 4 | `get_customer_balance` | `get_customer_balance` | no | yes | `customer_name` |
| 5 | `get_customer_history` | `get_customer_history` | no | yes | `customer_name` |
| 6 | `update_inventory` | `update_inventory` | yes | no | `product_name` |
| 7 | `check_inventory` | `check_inventory` | no | yes | — |
| 8 | `get_low_stock_products` | `get_low_stock_products` | no | yes | — |
| 9 | `record_expense` | `record_expense` | yes | no | `category`, `amount` |
| 10 | `get_daily_report` | `get_daily_report` | no | yes | — |
| 11 | `get_monthly_report` | `get_monthly_report` | no | yes | — |
| 12 | `get_product_performance` | `get_product_performance` | no | yes | — |
| 13 | `get_total_outstanding` | `get_total_outstanding` | no | yes | — |
| 14 | `add_product` | `add_product` | yes | no | `name` |
| 15 | `get_sales` | `get_sales` | no | yes | — |
| 16 | `get_expenses` | `get_expenses` | no | yes | — |
| 17 | `get_estimated_profit` | `get_estimated_profit` | no | yes | — |

The 12 tools required by the product brief are all present. Five additional tools (`add_product`,
`get_sales`, `get_expenses`, `get_low_stock_products`, `get_estimated_profit`) complete the intent
catalogue so that every business intent has a backend operation.

## `add_sale`

**Intent:** `add_sale` · **Confirmation required:** yes · **Read-only:** no

**Purpose.** Record goods sold to a customer (or a walk-in buyer). Stores the total, the amount paid now, the credit due, optional item lines, and reduces stock for item lines that match a product.

**Input JSON Schema**

```json
{
  "additionalProperties": false,
  "properties": {
    "customer_name": {
      "anyOf": [
        {
          "maxLength": 80,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Customer name; omit for a walk-in sale.",
      "title": "Customer Name"
    },
    "total_amount": {
      "anyOf": [
        {
          "exclusiveMinimum": 0.0,
          "maximum": 100000000.0,
          "type": "number"
        },
        {
          "type": "string"
        }
      ],
      "description": "Total sale value in rupees.",
      "title": "Total Amount"
    },
    "payment_received": {
      "anyOf": [
        {
          "maximum": 100000000.0,
          "minimum": 0.0,
          "type": "number"
        },
        {
          "type": "string"
        }
      ],
      "description": "Amount paid right now (0 for full credit).",
      "title": "Payment Received"
    },
    "payment_mode": {
      "anyOf": [
        {
          "enum": [
            "cash",
            "upi",
            "card",
            "other"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Payment Mode"
    },
    "items": {
      "items": {
        "additionalProperties": false,
        "properties": {
          "product_name": {
            "description": "Product name (Latin transliteration).",
            "maxLength": 80,
            "minLength": 1,
            "title": "Product Name",
            "type": "string"
          },
          "quantity": {
            "anyOf": [
              {
                "exclusiveMinimum": 0.0,
                "maximum": 1000000.0,
                "type": "number"
              },
              {
                "type": "string"
              }
            ],
            "description": "Quantity sold.",
            "title": "Quantity"
          },
          "unit": {
            "anyOf": [
              {
                "enum": [
                  "kg",
                  "gram",
                  "litre",
                  "ml",
                  "piece",
                  "packet",
                  "dozen",
                  "box",
                  "bottle",
                  "other"
                ],
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "description": "Unit of the quantity.",
            "title": "Unit"
          },
          "unit_price": {
            "anyOf": [
              {
                "maximum": 100000000.0,
                "minimum": 0.0,
                "type": "number"
              },
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "description": "Price per unit, if known.",
            "title": "Unit Price"
          },
          "line_total": {
            "anyOf": [
              {
                "maximum": 100000000.0,
                "minimum": 0.0,
                "type": "number"
              },
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "description": "Line total, if known.",
            "title": "Line Total"
          }
        },
        "required": [
          "product_name",
          "quantity"
        ],
        "title": "SaleItemInput",
        "type": "object"
      },
      "maxItems": 30,
      "title": "Items",
      "type": "array"
    },
    "note": {
      "anyOf": [
        {
          "maxLength": 300,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Note"
    },
    "business_date": {
      "anyOf": [
        {
          "format": "date",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Date of the sale; default today (IST).",
      "title": "Business Date"
    },
    "create_customer_if_missing": {
      "default": true,
      "description": "Create the customer if the name is new.",
      "title": "Create Customer If Missing",
      "type": "boolean"
    }
  },
  "required": [
    "total_amount",
    "payment_received"
  ],
  "title": "AddSaleInput",
  "type": "object"
}
```

**Required fields:** `total_amount`, `payment_received`

**Optional fields:** `customer_name`, `payment_mode`, `items`, `note`, `business_date`, `create_customer_if_missing`

**Validation rules**

- total_amount > 0 and <= 10,00,00,000; payment_received between 0 and total_amount.
- customer_name is required when payment_received < total_amount (walk-in sales must be fully paid).
- Each item needs product_name and quantity > 0; unit is one of kg, gram, litre, ml, piece, packet, dozen, box, bottle, other.
- If every item has a line_total (or unit_price to compute it), their sum must equal total_amount within 0.01.
- If customer_name is new and create_customer_if_missing is true, the customer is created in the same transaction.
- Stock is reduced only for items that match an existing product; a sale that would make stock negative fails with INSUFFICIENT_STOCK.
- business_date defaults to today (Asia/Kolkata) and may not be in the future (enforced by the pipeline).

**Expected backend response (`data`)**

sale_id, customer_name, customer_created, total_amount, payment_received, amount_due, customer_balance_after (computed by the backend), business_date, items_count, stock_updated[], unmatched_items[].

**Error handling**

| Error code | Meaning |
|---|---|
| `INVALID_ARGUMENTS` | Arguments failed Pydantic validation (missing, wrong type, out of range, extra field). Nothing was executed. |
| `CUSTOMER_NOT_FOUND` | No customer matches the name (exact or close spelling). details.suggestions lists up to 3 close names. |
| `CUSTOMER_REQUIRED` | A credit sale (payment_received < total_amount) needs a customer_name. |
| `INSUFFICIENT_STOCK` | The operation would make stock negative. details: product_name, available, requested, unit. |
| `BACKEND_ERROR` | Unexpected backend exception. The transaction was rolled back; the same idempotency key may be retried safely. |

**Confirmation and idempotency.** The pipeline calls `preflight` first, asks the shopkeeper to confirm, then executes with `idempotency_key = confirmation_id`. The backend checks and stores that key in the same SQLite transaction as the write, so a repeated confirmation returns the stored result with `duplicate: true` and writes nothing new. A failed attempt stores no key and may be retried.

## `record_payment`

**Intent:** `record_payment` · **Confirmation required:** yes · **Read-only:** no

**Purpose.** Record a payment from an existing customer against their outstanding balance. This is not a new sale; it reduces the customer's balance and may create an advance if the payment exceeds the balance.

**Input JSON Schema**

```json
{
  "additionalProperties": false,
  "properties": {
    "customer_name": {
      "maxLength": 80,
      "minLength": 1,
      "title": "Customer Name",
      "type": "string"
    },
    "amount": {
      "anyOf": [
        {
          "exclusiveMinimum": 0.0,
          "maximum": 100000000.0,
          "type": "number"
        },
        {
          "type": "string"
        }
      ],
      "title": "Amount"
    },
    "payment_mode": {
      "anyOf": [
        {
          "enum": [
            "cash",
            "upi",
            "card",
            "other"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Payment Mode"
    },
    "note": {
      "anyOf": [
        {
          "maxLength": 300,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Note"
    },
    "business_date": {
      "anyOf": [
        {
          "format": "date",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Business Date"
    }
  },
  "required": [
    "customer_name",
    "amount"
  ],
  "title": "RecordPaymentInput",
  "type": "object"
}
```

**Required fields:** `customer_name`, `amount`

**Optional fields:** `payment_mode`, `note`, `business_date`

**Validation rules**

- customer_name must match an existing customer (exact or close spelling); never auto-creates a customer.
- amount > 0 and <= 10,00,00,000.
- Overpayment is allowed and reported as advance_amount; the balance may become negative.
- business_date defaults to today (Asia/Kolkata).

**Expected backend response (`data`)**

payment_id, customer_name, amount, payment_mode, business_date, customer_balance_after, advance_amount.

**Error handling**

| Error code | Meaning |
|---|---|
| `INVALID_ARGUMENTS` | Arguments failed Pydantic validation (missing, wrong type, out of range, extra field). Nothing was executed. |
| `CUSTOMER_NOT_FOUND` | No customer matches the name (exact or close spelling). details.suggestions lists up to 3 close names. |
| `BACKEND_ERROR` | Unexpected backend exception. The transaction was rolled back; the same idempotency key may be retried safely. |

**Confirmation and idempotency.** The pipeline calls `preflight` first, asks the shopkeeper to confirm, then executes with `idempotency_key = confirmation_id`. The backend checks and stores that key in the same SQLite transaction as the write, so a repeated confirmation returns the stored result with `duplicate: true` and writes nothing new. A failed attempt stores no key and may be retried.

## `add_customer`

**Intent:** `add_customer` · **Confirmation required:** yes · **Read-only:** no

**Purpose.** Create a customer record for the shop so future sales and payments can be tracked against their name.

**Input JSON Schema**

```json
{
  "additionalProperties": false,
  "properties": {
    "name": {
      "maxLength": 80,
      "minLength": 1,
      "title": "Name",
      "type": "string"
    },
    "phone": {
      "anyOf": [
        {
          "maxLength": 20,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Phone"
    },
    "note": {
      "anyOf": [
        {
          "maxLength": 300,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Note"
    }
  },
  "required": [
    "name"
  ],
  "title": "AddCustomerInput",
  "type": "object"
}
```

**Required fields:** `name`

**Optional fields:** `phone`, `note`

**Validation rules**

- name is required (1-80 chars).
- phone is optional; 6-15 digits after removing spaces, +, -; a leading 91 on a 12-digit number is dropped.
- A customer with the same normalised name in the shop raises CUSTOMER_EXISTS (no duplicate).

**Expected backend response (`data`)**

customer_id, customer_name, phone.

**Error handling**

| Error code | Meaning |
|---|---|
| `INVALID_ARGUMENTS` | Arguments failed Pydantic validation (missing, wrong type, out of range, extra field). Nothing was executed. |
| `CUSTOMER_EXISTS` | A customer with the same normalised name already exists in this shop. |
| `BACKEND_ERROR` | Unexpected backend exception. The transaction was rolled back; the same idempotency key may be retried safely. |

**Confirmation and idempotency.** The pipeline calls `preflight` first, asks the shopkeeper to confirm, then executes with `idempotency_key = confirmation_id`. The backend checks and stores that key in the same SQLite transaction as the write, so a repeated confirmation returns the stored result with `duplicate: true` and writes nothing new. A failed attempt stores no key and may be retried.

## `get_customer_balance`

**Intent:** `get_customer_balance` · **Confirmation required:** no · **Read-only:** yes

**Purpose.** Return the customer's current outstanding balance, calculated by the backend from all sales and payments.

**Input JSON Schema**

```json
{
  "additionalProperties": false,
  "properties": {
    "customer_name": {
      "maxLength": 80,
      "minLength": 1,
      "title": "Customer Name",
      "type": "string"
    }
  },
  "required": [
    "customer_name"
  ],
  "title": "GetCustomerBalanceInput",
  "type": "object"
}
```

**Required fields:** `customer_name`

**Optional fields:** _none_

**Validation rules**

- customer_name must match an existing customer.
- balance = sum(sale total - sale payment_received) - sum(payments); positive = owes, negative = advance.

**Expected backend response (`data`)**

customer_name, balance, advance_amount (0.00 unless the balance is negative).

**Error handling**

| Error code | Meaning |
|---|---|
| `INVALID_ARGUMENTS` | Arguments failed Pydantic validation (missing, wrong type, out of range, extra field). Nothing was executed. |
| `CUSTOMER_NOT_FOUND` | No customer matches the name (exact or close spelling). details.suggestions lists up to 3 close names. |
| `BACKEND_ERROR` | Unexpected backend exception. The transaction was rolled back; the same idempotency key may be retried safely. |

**Confirmation.** Not required: read-only tools execute immediately and never write to the database.

## `get_customer_history`

**Intent:** `get_customer_history` · **Confirmation required:** no · **Read-only:** yes

**Purpose.** Return the customer's latest sale and payment entries, newest first, plus their current balance.

**Input JSON Schema**

```json
{
  "additionalProperties": false,
  "properties": {
    "customer_name": {
      "maxLength": 80,
      "minLength": 1,
      "title": "Customer Name",
      "type": "string"
    },
    "limit": {
      "default": 10,
      "maximum": 50,
      "minimum": 1,
      "title": "Limit",
      "type": "integer"
    }
  },
  "required": [
    "customer_name"
  ],
  "title": "GetCustomerHistoryInput",
  "type": "object"
}
```

**Required fields:** `customer_name`

**Optional fields:** `limit`

**Validation rules**

- customer_name must match an existing customer.
- limit is between 1 and 50 (default 10).

**Expected backend response (`data`)**

customer_name, balance, entries[] (type sale|payment, id, date, amounts), count.

**Error handling**

| Error code | Meaning |
|---|---|
| `INVALID_ARGUMENTS` | Arguments failed Pydantic validation (missing, wrong type, out of range, extra field). Nothing was executed. |
| `CUSTOMER_NOT_FOUND` | No customer matches the name (exact or close spelling). details.suggestions lists up to 3 close names. |
| `BACKEND_ERROR` | Unexpected backend exception. The transaction was rolled back; the same idempotency key may be retried safely. |

**Confirmation.** Not required: read-only tools execute immediately and never write to the database.

## `update_inventory`

**Intent:** `update_inventory` · **Confirmation required:** yes · **Read-only:** no

**Purpose.** Change the stock quantity of an existing product and write an inventory movement.

**Input JSON Schema**

```json
{
  "additionalProperties": false,
  "properties": {
    "product_name": {
      "maxLength": 80,
      "minLength": 1,
      "title": "Product Name",
      "type": "string"
    },
    "new_quantity": {
      "anyOf": [
        {
          "maximum": 1000000.0,
          "minimum": 0.0,
          "type": "number"
        },
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Set stock to this absolute quantity.",
      "title": "New Quantity"
    },
    "delta": {
      "anyOf": [
        {
          "maximum": 1000000.0,
          "minimum": -1000000.0,
          "type": "number"
        },
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Add (positive) or remove (negative) this quantity.",
      "title": "Delta"
    },
    "reason": {
      "anyOf": [
        {
          "maxLength": 120,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Reason"
    }
  },
  "required": [
    "product_name"
  ],
  "title": "UpdateInventoryInput",
  "type": "object"
}
```

**Required fields:** `product_name`

**Optional fields:** `new_quantity`, `delta`, `reason`

**Validation rules**

- product_name must match an existing product.
- Provide exactly one of new_quantity (absolute set) or delta (positive adds, negative subtracts).
- Resulting stock may not be negative; otherwise INSUFFICIENT_STOCK.
- low_stock is true when the new stock is at or below the product's low_stock_threshold (if a threshold is set).

**Expected backend response (`data`)**

product_name, unit, previous_qty, new_qty, low_stock.

**Error handling**

| Error code | Meaning |
|---|---|
| `INVALID_ARGUMENTS` | Arguments failed Pydantic validation (missing, wrong type, out of range, extra field). Nothing was executed. |
| `PRODUCT_NOT_FOUND` | No product matches the name. details.suggestions lists up to 3 close names. |
| `INSUFFICIENT_STOCK` | The operation would make stock negative. details: product_name, available, requested, unit. |
| `BACKEND_ERROR` | Unexpected backend exception. The transaction was rolled back; the same idempotency key may be retried safely. |

**Confirmation and idempotency.** The pipeline calls `preflight` first, asks the shopkeeper to confirm, then executes with `idempotency_key = confirmation_id`. The backend checks and stores that key in the same SQLite transaction as the write, so a repeated confirmation returns the stored result with `duplicate: true` and writes nothing new. A failed attempt stores no key and may be retried.

## `check_inventory`

**Intent:** `check_inventory` · **Confirmation required:** no · **Read-only:** yes

**Purpose.** Return the current stock quantity for a named product, or all products when no name is given.

**Input JSON Schema**

```json
{
  "additionalProperties": false,
  "properties": {
    "product_name": {
      "anyOf": [
        {
          "maxLength": 80,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Product Name"
    }
  },
  "title": "CheckInventoryInput",
  "type": "object"
}
```

**Required fields:** _none_

**Optional fields:** `product_name`

**Validation rules**

- product_name is optional; when given it must match an existing product.
- Quantities are returned as decimal strings with their unit.

**Expected backend response (`data`)**

product (or null), products[] (product_id, product_name, quantity, unit, sale_price, purchase_price, low_stock_threshold, low_stock), count.

**Error handling**

| Error code | Meaning |
|---|---|
| `INVALID_ARGUMENTS` | Arguments failed Pydantic validation (missing, wrong type, out of range, extra field). Nothing was executed. |
| `PRODUCT_NOT_FOUND` | No product matches the name. details.suggestions lists up to 3 close names. |
| `BACKEND_ERROR` | Unexpected backend exception. The transaction was rolled back; the same idempotency key may be retried safely. |

**Confirmation.** Not required: read-only tools execute immediately and never write to the database.

## `get_low_stock_products`

**Intent:** `get_low_stock_products` · **Confirmation required:** no · **Read-only:** yes

**Purpose.** Return every product whose stock is at or below the threshold set on it, lowest stock first.

**Input JSON Schema**

```json
{
  "additionalProperties": false,
  "properties": {},
  "title": "GetLowStockProductsInput",
  "type": "object"
}
```

**Required fields:** _none_

**Optional fields:** _none_

**Validation rules**

- Only products with low_stock_threshold > 0 can be low; threshold 0 means alerts are off.

**Expected backend response (`data`)**

products[] (product_name, quantity, unit, low_stock_threshold), count.

**Error handling**

| Error code | Meaning |
|---|---|
| `INVALID_ARGUMENTS` | Arguments failed Pydantic validation (missing, wrong type, out of range, extra field). Nothing was executed. |
| `BACKEND_ERROR` | Unexpected backend exception. The transaction was rolled back; the same idempotency key may be retried safely. |

**Confirmation.** Not required: read-only tools execute immediately and never write to the database.

## `record_expense`

**Intent:** `record_expense` · **Confirmation required:** yes · **Read-only:** no

**Purpose.** Record money spent on the shop under a category (electricity, rent, transport, supplies, tea, salary, repair, other).

**Input JSON Schema**

```json
{
  "additionalProperties": false,
  "properties": {
    "category": {
      "maxLength": 40,
      "minLength": 1,
      "title": "Category",
      "type": "string"
    },
    "amount": {
      "anyOf": [
        {
          "exclusiveMinimum": 0.0,
          "maximum": 100000000.0,
          "type": "number"
        },
        {
          "type": "string"
        }
      ],
      "title": "Amount"
    },
    "payment_mode": {
      "anyOf": [
        {
          "enum": [
            "cash",
            "upi",
            "card",
            "other"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Payment Mode"
    },
    "note": {
      "anyOf": [
        {
          "maxLength": 300,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Note"
    },
    "business_date": {
      "anyOf": [
        {
          "format": "date",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Business Date"
    }
  },
  "required": [
    "category",
    "amount"
  ],
  "title": "RecordExpenseInput",
  "type": "object"
}
```

**Required fields:** `category`, `amount`

**Optional fields:** `payment_mode`, `note`, `business_date`

**Validation rules**

- category is required (1-40 chars, stored lowercase).
- amount > 0 and <= 10,00,00,000.
- business_date defaults to today (Asia/Kolkata).

**Expected backend response (`data`)**

expense_id, category, amount, payment_mode, business_date, note.

**Error handling**

| Error code | Meaning |
|---|---|
| `INVALID_ARGUMENTS` | Arguments failed Pydantic validation (missing, wrong type, out of range, extra field). Nothing was executed. |
| `BACKEND_ERROR` | Unexpected backend exception. The transaction was rolled back; the same idempotency key may be retried safely. |

**Confirmation and idempotency.** The pipeline calls `preflight` first, asks the shopkeeper to confirm, then executes with `idempotency_key = confirmation_id`. The backend checks and stores that key in the same SQLite transaction as the write, so a repeated confirmation returns the stored result with `duplicate: true` and writes nothing new. A failed attempt stores no key and may be retried.

## `get_daily_report`

**Intent:** `get_daily_report` · **Confirmation required:** no · **Read-only:** yes

**Purpose.** Return sales, credit given, money collected, expenses and total outstanding for one day (default today, IST).

**Input JSON Schema**

```json
{
  "additionalProperties": false,
  "properties": {
    "date": {
      "anyOf": [
        {
          "format": "date",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Date"
    }
  },
  "title": "GetDailyReportInput",
  "type": "object"
}
```

**Required fields:** _none_

**Optional fields:** `date`

**Validation rules**

- date defaults to today (Asia/Kolkata); format YYYY-MM-DD.
- All totals are computed by the backend from sales, payments and expenses for that business date.

**Expected backend response (`data`)**

date, sales_count, sales_total, sale_payments_received, credit_given, payments_collected, total_collected, expenses_total, expenses_by_category[], outstanding_total, top_products[].

**Error handling**

| Error code | Meaning |
|---|---|
| `INVALID_ARGUMENTS` | Arguments failed Pydantic validation (missing, wrong type, out of range, extra field). Nothing was executed. |
| `BACKEND_ERROR` | Unexpected backend exception. The transaction was rolled back; the same idempotency key may be retried safely. |

**Confirmation.** Not required: read-only tools execute immediately and never write to the database.

## `get_monthly_report`

**Intent:** `get_monthly_report` · **Confirmation required:** no · **Read-only:** yes

**Purpose.** Return sales, credit given, money collected, expenses, total outstanding and top products for a month.

**Input JSON Schema**

```json
{
  "additionalProperties": false,
  "properties": {
    "month": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Month as YYYY-MM; default current month.",
      "title": "Month"
    }
  },
  "title": "GetMonthlyReportInput",
  "type": "object"
}
```

**Required fields:** _none_

**Optional fields:** `month`

**Validation rules**

- month is YYYY-MM; defaults to the current month (Asia/Kolkata).
- All totals are computed by the backend from the records in that month.

**Expected backend response (`data`)**

month, start_date, end_date, sales_count, sales_total, sale_payments_received, credit_given, payments_collected, total_collected, expenses_total, expenses_by_category[], outstanding_total, top_products[].

**Error handling**

| Error code | Meaning |
|---|---|
| `INVALID_ARGUMENTS` | Arguments failed Pydantic validation (missing, wrong type, out of range, extra field). Nothing was executed. |
| `INVALID_MONTH` | See the backend logs. |
| `BACKEND_ERROR` | Unexpected backend exception. The transaction was rolled back; the same idempotency key may be retried safely. |

**Confirmation.** Not required: read-only tools execute immediately and never write to the database.

## `get_product_performance`

**Intent:** `get_product_performance` · **Confirmation required:** no · **Read-only:** yes

**Purpose.** Aggregate sale item lines by product for a period and return the best sellers first.

**Input JSON Schema**

```json
{
  "additionalProperties": false,
  "properties": {
    "period": {
      "default": "this_month",
      "enum": [
        "today",
        "yesterday",
        "this_week",
        "last_week",
        "this_month",
        "last_month",
        "all",
        "custom"
      ],
      "title": "Period",
      "type": "string"
    },
    "date": {
      "anyOf": [
        {
          "format": "date",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Date"
    },
    "limit": {
      "default": 5,
      "maximum": 20,
      "minimum": 1,
      "title": "Limit",
      "type": "integer"
    }
  },
  "title": "GetProductPerformanceInput",
  "type": "object"
}
```

**Required fields:** _none_

**Optional fields:** `period`, `date`, `limit`

**Validation rules**

- period is one of today, yesterday, this_week, last_week, this_month, last_month, all (default this_month); date overrides period with a single day.
- limit is between 1 and 20 (default 5).
- Only sales with item lines are counted; has_item_data is false when no item lines exist in the period.

**Expected backend response (`data`)**

period, start_date, end_date, products[] (product_name, unit, quantity, revenue, lines), has_item_data, total_item_revenue.

**Error handling**

| Error code | Meaning |
|---|---|
| `INVALID_ARGUMENTS` | Arguments failed Pydantic validation (missing, wrong type, out of range, extra field). Nothing was executed. |
| `BACKEND_ERROR` | Unexpected backend exception. The transaction was rolled back; the same idempotency key may be retried safely. |

**Confirmation.** Not required: read-only tools execute immediately and never write to the database.

## `get_total_outstanding`

**Intent:** `get_total_outstanding` · **Confirmation required:** no · **Read-only:** yes

**Purpose.** Sum every customer's outstanding balance and return the count, total and the largest balances.

**Input JSON Schema**

```json
{
  "additionalProperties": false,
  "properties": {},
  "title": "GetTotalOutstandingInput",
  "type": "object"
}
```

**Required fields:** _none_

**Optional fields:** _none_

**Validation rules**

- Only positive balances are counted (advances are not netted off).
- Customers list is the top 5 by balance.

**Expected backend response (`data`)**

count, total_outstanding, customers[] (customer_id, customer_name, balance).

**Error handling**

| Error code | Meaning |
|---|---|
| `INVALID_ARGUMENTS` | Arguments failed Pydantic validation (missing, wrong type, out of range, extra field). Nothing was executed. |
| `BACKEND_ERROR` | Unexpected backend exception. The transaction was rolled back; the same idempotency key may be retried safely. |

**Confirmation.** Not required: read-only tools execute immediately and never write to the database.

## `add_product`

**Intent:** `add_product` · **Confirmation required:** yes · **Read-only:** no

**Purpose.** Create a product record for stock tracking, optionally with sale price, purchase price and opening stock.

**Input JSON Schema**

```json
{
  "additionalProperties": false,
  "properties": {
    "name": {
      "maxLength": 80,
      "minLength": 1,
      "title": "Name",
      "type": "string"
    },
    "unit": {
      "default": "piece",
      "enum": [
        "kg",
        "gram",
        "litre",
        "ml",
        "piece",
        "packet",
        "dozen",
        "box",
        "bottle",
        "other"
      ],
      "title": "Unit",
      "type": "string"
    },
    "sale_price": {
      "anyOf": [
        {
          "maximum": 100000000.0,
          "minimum": 0.0,
          "type": "number"
        },
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Sale Price"
    },
    "purchase_price": {
      "anyOf": [
        {
          "maximum": 100000000.0,
          "minimum": 0.0,
          "type": "number"
        },
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Purchase Price"
    },
    "opening_stock": {
      "anyOf": [
        {
          "maximum": 1000000.0,
          "minimum": 0.0,
          "type": "number"
        },
        {
          "type": "string"
        }
      ],
      "default": "0",
      "title": "Opening Stock"
    },
    "low_stock_threshold": {
      "anyOf": [
        {
          "maximum": 1000000.0,
          "minimum": 0.0,
          "type": "number"
        },
        {
          "type": "string"
        }
      ],
      "default": "0",
      "title": "Low Stock Threshold"
    }
  },
  "required": [
    "name"
  ],
  "title": "AddProductInput",
  "type": "object"
}
```

**Required fields:** `name`

**Optional fields:** `unit`, `sale_price`, `purchase_price`, `opening_stock`, `low_stock_threshold`

**Validation rules**

- name is required; a product with the same normalised name in the shop raises PRODUCT_EXISTS.
- unit defaults to piece; sale_price, purchase_price, opening_stock and low_stock_threshold are >= 0.
- opening_stock > 0 writes an opening_stock inventory movement.

**Expected backend response (`data`)**

product_id, product_name, unit, sale_price, purchase_price, stock_qty, low_stock_threshold.

**Error handling**

| Error code | Meaning |
|---|---|
| `INVALID_ARGUMENTS` | Arguments failed Pydantic validation (missing, wrong type, out of range, extra field). Nothing was executed. |
| `PRODUCT_EXISTS` | A product with the same normalised name already exists in this shop. |
| `BACKEND_ERROR` | Unexpected backend exception. The transaction was rolled back; the same idempotency key may be retried safely. |

**Confirmation and idempotency.** The pipeline calls `preflight` first, asks the shopkeeper to confirm, then executes with `idempotency_key = confirmation_id`. The backend checks and stores that key in the same SQLite transaction as the write, so a repeated confirmation returns the stored result with `duplicate: true` and writes nothing new. A failed attempt stores no key and may be retried.

## `get_sales`

**Intent:** `get_sales` · **Confirmation required:** no · **Read-only:** yes

**Purpose.** Return the number of sales, total value, amount received and amount due, plus the latest sale rows.

**Input JSON Schema**

```json
{
  "additionalProperties": false,
  "properties": {
    "period": {
      "default": "today",
      "enum": [
        "today",
        "yesterday",
        "this_week",
        "last_week",
        "this_month",
        "last_month",
        "all",
        "custom"
      ],
      "title": "Period",
      "type": "string"
    },
    "date": {
      "anyOf": [
        {
          "format": "date",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Date"
    },
    "customer_name": {
      "anyOf": [
        {
          "maxLength": 80,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Customer Name"
    },
    "limit": {
      "default": 20,
      "maximum": 100,
      "minimum": 1,
      "title": "Limit",
      "type": "integer"
    }
  },
  "title": "GetSalesInput",
  "type": "object"
}
```

**Required fields:** _none_

**Optional fields:** `period`, `date`, `customer_name`, `limit`

**Validation rules**

- period defaults to today; date overrides period with a single day.
- customer_name, when given, must match an existing customer.
- limit is between 1 and 100 (default 20).

**Expected backend response (`data`)**

period, start_date, end_date, count, total_amount, payment_received, amount_due, sales[].

**Error handling**

| Error code | Meaning |
|---|---|
| `INVALID_ARGUMENTS` | Arguments failed Pydantic validation (missing, wrong type, out of range, extra field). Nothing was executed. |
| `CUSTOMER_NOT_FOUND` | No customer matches the name (exact or close spelling). details.suggestions lists up to 3 close names. |
| `BACKEND_ERROR` | Unexpected backend exception. The transaction was rolled back; the same idempotency key may be retried safely. |

**Confirmation.** Not required: read-only tools execute immediately and never write to the database.

## `get_expenses`

**Intent:** `get_expenses` · **Confirmation required:** no · **Read-only:** yes

**Purpose.** Return the number of expense entries, total, totals by category, and the latest entries.

**Input JSON Schema**

```json
{
  "additionalProperties": false,
  "properties": {
    "period": {
      "default": "this_month",
      "enum": [
        "today",
        "yesterday",
        "this_week",
        "last_week",
        "this_month",
        "last_month",
        "all",
        "custom"
      ],
      "title": "Period",
      "type": "string"
    },
    "date": {
      "anyOf": [
        {
          "format": "date",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Date"
    },
    "category": {
      "anyOf": [
        {
          "maxLength": 40,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Category"
    },
    "limit": {
      "default": 50,
      "maximum": 200,
      "minimum": 1,
      "title": "Limit",
      "type": "integer"
    }
  },
  "title": "GetExpensesInput",
  "type": "object"
}
```

**Required fields:** _none_

**Optional fields:** `period`, `date`, `category`, `limit`

**Validation rules**

- period defaults to this_month; date overrides period with a single day.
- category filters by exact lowercase category name.
- limit is between 1 and 200 (default 50).

**Expected backend response (`data`)**

period, start_date, end_date, count, total_amount, by_category[], expenses[].

**Error handling**

| Error code | Meaning |
|---|---|
| `INVALID_ARGUMENTS` | Arguments failed Pydantic validation (missing, wrong type, out of range, extra field). Nothing was executed. |
| `BACKEND_ERROR` | Unexpected backend exception. The transaction was rolled back; the same idempotency key may be retried safely. |

**Confirmation.** Not required: read-only tools execute immediately and never write to the database.

## `get_estimated_profit`

**Intent:** `get_estimated_profit` · **Confirmation required:** no · **Read-only:** yes

**Purpose.** Compute sales minus cost of goods sold (from each product's purchase_price) minus shop expenses. Sales without cost data are excluded and reported as uncosted_revenue.

**Input JSON Schema**

```json
{
  "additionalProperties": false,
  "properties": {
    "period": {
      "default": "this_month",
      "enum": [
        "today",
        "yesterday",
        "this_week",
        "last_week",
        "this_month",
        "last_month",
        "all",
        "custom"
      ],
      "title": "Period",
      "type": "string"
    },
    "date": {
      "anyOf": [
        {
          "format": "date",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Date"
    }
  },
  "title": "GetEstimatedProfitInput",
  "type": "object"
}
```

**Required fields:** _none_

**Optional fields:** `period`, `date`

**Validation rules**

- period defaults to this_month; date overrides period with a single day.
- estimated_profit = (sales_total - uncosted_revenue) - cogs - expenses_total.
- has_complete_cost_data is true only when uncosted_revenue is zero.

**Expected backend response (`data`)**

period, start_date, end_date, sales_total, revenue_with_known_cost, cogs, expenses_total, estimated_profit, uncosted_revenue, has_complete_cost_data.

**Error handling**

| Error code | Meaning |
|---|---|
| `INVALID_ARGUMENTS` | Arguments failed Pydantic validation (missing, wrong type, out of range, extra field). Nothing was executed. |
| `BACKEND_ERROR` | Unexpected backend exception. The transaction was rolled back; the same idempotency key may be retried safely. |

**Confirmation.** Not required: read-only tools execute immediately and never write to the database.
