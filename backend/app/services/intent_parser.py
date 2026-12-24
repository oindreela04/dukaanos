"""Structured intent extraction using Sarvam's reasoning model (sarvam-105b) via OpenAI-compatible tool calling.

Supported intents:
- add_sale
- record_payment
- add_customer
- get_customer_balance
- update_inventory
- check_inventory
- record_expense
- get_daily_report
- get_monthly_report
- get_product_performance
- unknown_intent

The LLM ONLY extracts structured arguments. Python (business_tools + voice_service) validates and computes all money.
"""
from .sarvam_service import LLMResult, SarvamClient

_MONEY = {"type": "string", "description": "Rupee amount in plain ASCII digits, e.g. '500' or '42.50'. Omit if not spoken."}
_QTY = {"type": "string", "description": "Numeric quantity in plain ASCII digits, e.g. '2' or '0.5'. Omit if not spoken."}
_EN = {"type": "string", "description": "Romanized English spelling of the name, e.g. 'Rahul', 'Rice'."}

INTENT_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "add_sale",
            "description": (
                "Record a sale (cash, UPI, partial payment, or full credit/udhaar). "
                "Examples: 'আজ রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি, সে ২০০ টাকা দিয়েছে', "
                "'Sold 2 packets of rice for 100 rupees', 'राम ने 300 रुपये का सामान उधार लिया'."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_name": {"type": "string", "description": "Customer name if mentioned (native script or English)."},
                    "customer_name_en": _EN,
                    "items": {
                        "type": "array",
                        "description": "Items sold. If only a lump sum was spoken (e.g. '৫০০ টাকার মাল'), pass one item with name='goods' and line_total='500'.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "name_en": _EN,
                                "quantity": _QTY,
                                "unit": {"type": "string"},
                                "unit_price": _MONEY,
                                "line_total": _MONEY,
                            },
                            "required": ["name"],
                        },
                    },
                    "total_amount": {**_MONEY, "description": "Overall bill total if spoken."},
                    "amount_paid": {
                        **_MONEY,
                        "description": (
                            "Amount received right now. Set '0' if full credit/udhaar (বাকি/ধার/उधार with no payment). "
                            "Omit if it is a normal cash/UPI sale with no mention of credit or partial payment."
                        ),
                    },
                    "payment_method": {"type": "string", "enum": ["cash", "upi", "card", "other"]},
                    "note": {"type": "string"},
                    "ambiguity_note": {"type": "string", "description": "Set ONLY if something is genuinely ambiguous."},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "record_payment",
            "description": (
                "Record a customer paying back money they owed (udhaar collection, no new goods sold). "
                "Examples: 'রাহুল ৩০০ টাকা জমা দিয়েছে', 'Rahul paid 200 rupees'."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_name": {"type": "string"},
                    "customer_name_en": _EN,
                    "amount": _MONEY,
                    "method": {"type": "string", "enum": ["cash", "upi", "card", "other"]},
                    "note": {"type": "string"},
                    "ambiguity_note": {"type": "string"},
                },
                "required": ["customer_name", "amount"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_customer",
            "description": "Add a new customer to the shop's ledger.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "name_en": _EN,
                    "phone": {"type": "string"},
                    "notes": {"type": "string"},
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_customer_balance",
            "description": (
                "Check how much a specific customer owes, OR list who owes money if no customer is named. "
                "Examples: 'রাহুলের কাছে কত টাকা বাকি?', 'Who owes me money?', 'राहुल का कितना बाकी है?'"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_name": {"type": "string", "description": "Omit if asking for all debtors / total outstanding."},
                    "customer_name_en": _EN,
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_inventory",
            "description": (
                "Add a new product or update stock quantity (restock, adjust, or set). "
                "Examples: '৫০ কেজি চাল স্টকে যোগ করো', 'Add 20 packets of biscuits at 10 rupees'."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "product_name": {"type": "string"},
                    "product_name_en": _EN,
                    "action": {"type": "string", "enum": ["restock", "adjustment", "set", "create"]},
                    "quantity": _QTY,
                    "unit": {"type": "string"},
                    "purchase_price": _MONEY,
                    "selling_price": _MONEY,
                    "low_stock_threshold": _QTY,
                    "note": {"type": "string"},
                },
                "required": ["product_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_inventory",
            "description": (
                "Check stock level of a specific product OR list low-stock products needing restock. "
                "Examples: 'কোন কোন জিনিস কম আছে?', 'How much rice is in stock?', 'Which products need restocking?'"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "product_name": {"type": "string", "description": "Omit to list all low-stock items."},
                    "product_name_en": _EN,
                    "low_stock_only": {"type": "boolean"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "record_expense",
            "description": (
                "Record a shop expense. Examples: 'বিদ্যুৎ বিল ১২০০ টাকা খরচ হয়েছে', "
                "'Paid 500 for transport', 'दुकान का किराया 5000 रुपये दिया'."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "description": "One of: rent, electricity, salary, transport, purchase, maintenance, tea_snacks, other.",
                    },
                    "amount": _MONEY,
                    "description": {"type": "string"},
                    "expense_date": {"type": "string", "description": "YYYY-MM-DD if a specific past date was mentioned."},
                    "ambiguity_note": {"type": "string"},
                },
                "required": ["amount"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_daily_report",
            "description": "Get today's (or a specific date's) sales, cash received, expenses, and estimated profit.",
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {"type": "string", "description": "YYYY-MM-DD if asking about a specific day; omit for today."},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_monthly_report",
            "description": "Get this month's (or a specific month's) sales, expenses, and estimated profit.",
            "parameters": {
                "type": "object",
                "properties": {
                    "month": {"type": "string", "description": "YYYY-MM if a specific month is requested; omit for current month."},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_product_performance",
            "description": "Get best-selling / top products by revenue and quantity. Example: 'কোন জিনিস সবচেয়ে বেশি বিক্রি হচ্ছে?'",
            "parameters": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "description": "Default 5."},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "unknown_intent",
            "description": "Use when the utterance is off-topic, too unclear to map to a shop operation, or needs clarification.",
            "parameters": {
                "type": "object",
                "properties": {
                    "clarification_question": {
                        "type": "string",
                        "description": "ONE short helpful question in the user's language (Bengali, Hindi, or English).",
                    },
                    "reason": {"type": "string"},
                },
                "required": ["clarification_question"],
            },
        },
    },
]

SUPPORTED_INTENTS = {t["function"]["name"] for t in INTENT_TOOLS}


def build_system_prompt(
    shop_name: str,
    language: str,
    known_customers: list[str],
    known_products: list[str],
) -> str:
    cust_hint = ", ".join(known_customers[:30]) if known_customers else "(none yet)"
    prod_hint = ", ".join(known_products[:30]) if known_products else "(none yet)"
    return (
        f"You are the intent-extraction engine for DukaanOS, an AI assistant for the Indian kirana shop '{shop_name}'.\n"
        f"The shopkeeper speaks Bengali (bn-IN), Hindi (hi-IN), English (en-IN), or code-mixed sentences.\n"
        f"Current language context: {language}.\n"
        f"Known customers: {cust_hint}\n"
        f"Known products: {prod_hint}\n\n"
        "STRICT RULES:\n"
        "1. Always call EXACTLY ONE tool from the provided list.\n"
        "2. Convert spoken numbers (including Bengali/Hindi words and numerals like ৫০০, ২০০, পাঁচশো, दो सौ) to plain ASCII digits ('500', '200').\n"
        "3. NEVER invent prices, quantities, customer names, or totals that were not spoken.\n"
        "4. Always provide `customer_name_en` / `product_name_en` in clean romanized English when a name is in Bengali or Hindi script (e.g., রাহুল -> 'Rahul', চাল -> 'rice') so database matching works across scripts. Match known customer/product names when clearly referring to them.\n"
        "5. If the shopkeeper says 'আজ রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি। সে ২০০ টাকা দিয়েছে', call `add_sale` with customer_name='রাহুল', customer_name_en='Rahul', items=[{name:'মাল', name_en:'goods', quantity:'1', line_total:'500'}], total_amount='500', amount_paid='200'.\n"
        "6. If the user is correcting the previous message (e.g., 'না, ৩০০ টাকা হবে' / 'no, make it 300'), combine the correction with the prior turn's context to emit the complete corrected tool call.\n"
        "7. If essential information is missing or the message is not a shop operation, call `unknown_intent` with one short question in the user's language."
    )


async def parse_intent(
    sarvam: SarvamClient,
    *,
    transcript: str,
    language: str,
    shop_name: str,
    known_customers: list[str],
    known_products: list[str],
    history: list[dict],
    session_id: str,
) -> LLMResult:
    messages = [{"role": "system", "content": build_system_prompt(shop_name, language, known_customers, known_products)}]
    # Include up to last 6 turns of conversation context for corrections / follow-ups
    for m in history[-6:]:
        messages.append({"role": m["role"], "content": m["text"][:400]})
    messages.append({"role": "user", "content": transcript})
    return await sarvam.chat_tools(messages=messages, tools=INTENT_TOOLS, session_id=session_id)
