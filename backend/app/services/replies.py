"""Trilingual (Bengali, Hindi, English) natural replies built ONLY from real database results.

Kept concise because Bulbul TTS is billed per character.
"""
from ..money import fmt_rupees_human, to_paise

LANGS = ("bn-IN", "hi-IN", "en-IN")


def pick_lang(lang: str | None, fallback: str = "bn-IN") -> str:
    if lang in LANGS:
        return lang
    return fallback if fallback in LANGS else "bn-IN"


def _rs(money_str: str | None, lang: str) -> str:
    p = to_paise(money_str) or 0
    h = fmt_rupees_human(p)
    return {"bn-IN": f"{h} টাকা", "hi-IN": f"{h} रुपये", "en-IN": f"{h} rupees"}[pick_lang(lang)]


def reply_sale(sale: dict, lang: str) -> str:
    lang = pick_lang(lang)
    total = _rs(sale["total"], lang)
    paid = _rs(sale["amount_paid"], lang)
    due_p = to_paise(sale["due"]) or 0
    cust = sale.get("customer_name")
    out_str = sale.get("customer_outstanding_after")

    if cust and due_p > 0:
        due = _rs(sale["due"], lang)
        bal = _rs(out_str, lang)
        paid_p = to_paise(sale["amount_paid"]) or 0
        if paid_p > 0:
            return {
                "bn-IN": f"{cust}-এর নামে {total}-এর বিক্রি লেখা হয়েছে। জমা {paid}, এই বারের বাকি {due}। এখন মোট বাকি {bal}।",
                "hi-IN": f"{cust} के नाम {total} की बिक्री दर्ज हुई। जमा {paid}, इस बार का बाकी {due}। अब कुल बाकी {bal}।",
                "en-IN": f"Sale of {total} recorded for {cust}. Paid {paid}, due {due}. Total outstanding is now {bal}.",
            }[lang]
        return {
            "bn-IN": f"{cust}-এর নামে {total} বাকি বিক্রি লেখা হয়েছে। এখন মোট বাকি {bal}।",
            "hi-IN": f"{cust} के नाम {total} की उधार बिक्री दर्ज हुई। अब कुल बाकी {bal}।",
            "en-IN": f"Credit sale of {total} recorded for {cust}. Total outstanding is now {bal}.",
        }[lang]

    items_desc = ", ".join(f"{it['item_name']} {it['quantity']}" for it in sale.get("items", [])[:3])
    if cust:
        return {
            "bn-IN": f"{cust}-এর {total}-এর বিক্রি ({items_desc}) নগদে লেখা হয়েছে।",
            "hi-IN": f"{cust} की {total} की बिक्री ({items_desc}) दर्ज हो गई।",
            "en-IN": f"Sale of {total} ({items_desc}) recorded for {cust}.",
        }[lang]
    return {
        "bn-IN": f"বিক্রি লেখা হয়েছে: {items_desc}। মোট {total}।",
        "hi-IN": f"बिक्री दर्ज हो गई: {items_desc}। कुल {total}।",
        "en-IN": f"Sale recorded: {items_desc}. Total {total}.",
    }[lang]


def reply_payment(payment: dict, lang: str) -> str:
    lang = pick_lang(lang)
    cust = payment.get("customer_name") or ""
    amt = _rs(payment["amount"], lang)
    bal_p = to_paise(payment.get("customer_outstanding_after")) or 0
    bal = _rs(payment.get("customer_outstanding_after"), lang)
    if bal_p <= 0:
        return {
            "bn-IN": f"{cust} {amt} জমা দিয়েছেন। ওনার আর কোনো বাকি নেই।",
            "hi-IN": f"{cust} ने {amt} जमा किए। अब कोई बाकी नहीं है।",
            "en-IN": f"{cust} paid {amt}. Their balance is now cleared.",
        }[lang]
    return {
        "bn-IN": f"{cust} {amt} জমা দিয়েছেন। এখন বাকি {bal}।",
        "hi-IN": f"{cust} ने {amt} जमा किए। अब बाकी {bal}।",
        "en-IN": f"{cust} paid {amt}. Remaining balance is {bal}.",
    }[lang]


def reply_customer_created(customer: dict, lang: str) -> str:
    lang = pick_lang(lang)
    name = customer["name"]
    return {
        "bn-IN": f"নতুন গ্রাহক {name} যোগ করা হয়েছে।",
        "hi-IN": f"नया ग्राहक {name} जोड़ दिया गया है।",
        "en-IN": f"Added new customer {name}.",
    }[lang]


def reply_customer_balance(data: dict, lang: str) -> str:
    lang = pick_lang(lang)
    if data.get("customer"):
        name = data["customer"]["name"]
        bal_p = to_paise(data["outstanding"]) or 0
        bal = _rs(data["outstanding"], lang)
        if bal_p <= 0:
            return {
                "bn-IN": f"{name}-এর কাছে কোনো টাকা বাকি নেই।",
                "hi-IN": f"{name} पर कोई पैसा बाकी नहीं है।",
                "en-IN": f"{name} has no outstanding balance.",
            }[lang]
        return {
            "bn-IN": f"{name}-এর কাছে মোট {bal} বাকি আছে।",
            "hi-IN": f"{name} पर कुल {bal} बाकी हैं।",
            "en-IN": f"{name} owes {bal}.",
        }[lang]
    total = _rs(data["total"], lang)
    custs = data.get("customers") or []
    if not custs:
        return {
            "bn-IN": "কারও কাছে কোনো টাকা বাকি নেই।",
            "hi-IN": "किसी पर कोई उधार बाकी नहीं है।",
            "en-IN": "Nobody owes you money right now.",
        }[lang]
    top = ", ".join(f"{c['name']} ({_rs(c['outstanding'], lang)})" for c in custs[:3])
    return {
        "bn-IN": f"মোট বাকি {total}। প্রধান বাকি: {top}।",
        "hi-IN": f"कुल बाकी {total} है। मुख्य बाकी: {top}।",
        "en-IN": f"Total outstanding is {total}. Top dues: {top}.",
    }[lang]


def reply_inventory_updated(product: dict, lang: str) -> str:
    lang = pick_lang(lang)
    name, qty, unit = product["name"], product["stock_qty"], product["unit"]
    return {
        "bn-IN": f"{name}-এর স্টক আপডেট হয়েছে। এখন মজুত আছে {qty} {unit}।",
        "hi-IN": f"{name} का स्टॉक अपडेट हो गया। अब {qty} {unit} मौजूद हैं।",
        "en-IN": f"Updated {name}. Current stock is {qty} {unit}.",
    }[lang]


def reply_inventory_check(data: dict, lang: str) -> str:
    lang = pick_lang(lang)
    if data.get("product"):
        p = data["product"]
        return {
            "bn-IN": f"{p['name']} মজুত আছে {p['stock_qty']} {p['unit']}।",
            "hi-IN": f"{p['name']} का स्टॉक {p['stock_qty']} {p['unit']} है।",
            "en-IN": f"{p['name']} has {p['stock_qty']} {p['unit']} in stock.",
        }[lang]
    low = data.get("low_stock") or []
    if not low:
        return {
            "bn-IN": "সব জিনিসের স্টক ঠিক আছে, কোনো কম স্টক নেই।",
            "hi-IN": "सभी सामान का स्टॉक ठीक है, कोई कम स्टॉक नहीं है।",
            "en-IN": "All products are well stocked; no low-stock alerts.",
        }[lang]
    names = ", ".join(f"{p['name']} ({p['stock_qty']} {p['unit']})" for p in low[:4])
    return {
        "bn-IN": f"{len(low)}টি জিনিসের স্টক কম আছে: {names}।",
        "hi-IN": f"{len(low)} सामान का स्टॉक कम है: {names}।",
        "en-IN": f"{len(low)} items are low in stock: {names}.",
    }[lang]


def reply_expense(exp: dict, lang: str) -> str:
    lang = pick_lang(lang)
    amt = _rs(exp["amount"], lang)
    cat = exp["category"].replace("_", " ")
    return {
        "bn-IN": f"{cat} বাবদ {amt} খরচ লেখা হয়েছে।",
        "hi-IN": f"{cat} के लिए {amt} खर्च दर्ज हो गया।",
        "en-IN": f"Recorded {amt} expense under {cat}.",
    }[lang]


def reply_daily_report(rep: dict, lang: str) -> str:
    lang = pick_lang(lang)
    rev = _rs(rep["revenue"], lang)
    cash = _rs(rep["cash_received"], lang)
    exp = _rs(rep["expenses"], lang)
    gp = _rs(rep["estimated_gross_profit"], lang)
    return {
        "bn-IN": f"আজকের বিক্রি {rev}, নগদ জমা {cash}, খরচ {exp}, আনুমানিক লাভ {gp}।",
        "hi-IN": f"आज की बिक्री {rev}, नकद प्राप्ति {cash}, खर्च {exp}, अनुमानित लाभ {gp}।",
        "en-IN": f"Today's revenue is {rev}, cash received {cash}, expenses {exp}, estimated gross profit {gp}.",
    }[lang]


def reply_monthly_report(rep: dict, lang: str) -> str:
    lang = pick_lang(lang)
    rev = _rs(rep["revenue"], lang)
    cash = _rs(rep["cash_received"], lang)
    exp = _rs(rep["expenses"], lang)
    gp = _rs(rep["estimated_gross_profit"], lang)
    return {
        "bn-IN": f"এই মাসের মোট বিক্রি {rev}, নগদ জমা {cash}, খরচ {exp}, আনুমানিক লাভ {gp}।",
        "hi-IN": f"इस महीने की कुल बिक्री {rev}, नकद प्राप्ति {cash}, खर्च {exp}, अनुमानित लाभ {gp}।",
        "en-IN": f"This month's revenue is {rev}, cash received {cash}, expenses {exp}, estimated gross profit {gp}.",
    }[lang]


def reply_product_perf(items: list[dict], lang: str) -> str:
    lang = pick_lang(lang)
    if not items:
        return {
            "bn-IN": "এখনও কোনো বিক্রির তথ্য নেই।",
            "hi-IN": "अभी तक बिक्री का कोई रिकॉर्ड नहीं है।",
            "en-IN": "No sales records yet to rank products.",
        }[lang]
    top = ", ".join(f"{it['name']} ({_rs(it['revenue'], lang)})" for it in items[:3])
    return {
        "bn-IN": f"সবচেয়ে বেশি বিক্রি হওয়া জিনিস: {top}।",
        "hi-IN": f"सबसे ज़्यादा बिकने वाले सामान: {top}।",
        "en-IN": f"Top selling products: {top}.",
    }[lang]


def reply_confirm_prompt(summary: str, reasons: list[str], lang: str) -> str:
    lang = pick_lang(lang)
    tail = {
        "bn-IN": " সেভ করব? হ্যাঁ বা না বলুন।",
        "hi-IN": " सेव करूँ? हाँ या ना बोलिए।",
        "en-IN": " Shall I save this? Say yes or no.",
    }[lang]
    prefix = " ".join(reasons) + " " if reasons else ""
    return (prefix + summary + tail).strip()


def reply_cancelled(lang: str) -> str:
    return {
        "bn-IN": "ঠিক আছে, বাতিল করা হলো। কিছু সেভ হয়নি।",
        "hi-IN": "ठीक है, रद्द कर दिया। कुछ सेव नहीं हुआ।",
        "en-IN": "Okay, cancelled. Nothing was saved.",
    }[pick_lang(lang)]


def reply_error(kind: str, lang: str) -> str:
    lang = pick_lang(lang)
    table = {
        "not_configured": {
            "bn-IN": "সার্ভারে Sarvam API key সেট করা নেই। কিছু সেভ হয়নি।",
            "hi-IN": "सर्वर पर Sarvam API key सेट नहीं है। कुछ सेव नहीं हुआ।",
            "en-IN": "Sarvam API key is not configured on the server. Nothing was saved.",
        },
        "auth": {
            "bn-IN": "Sarvam API key সঠিক নয়। কিছু সেভ হয়নি।",
            "hi-IN": "Sarvam API key सही नहीं है। कुछ सेव नहीं हुआ।",
            "en-IN": "Sarvam API key was rejected. Nothing was saved.",
        },
        "credits": {
            "bn-IN": "Sarvam ক্রেডিট শেষ হয়ে গেছে। কিছু সেভ হয়নি।",
            "hi-IN": "Sarvam क्रेडिट खत्म हो गए हैं। कुछ सेव नहीं हुआ।",
            "en-IN": "Sarvam credits are exhausted. Nothing was saved.",
        },
        "network": {
            "bn-IN": "নেটওয়ার্কে সমস্যা। কিছু সেভ হয়নি, আবার চেষ্টা করুন।",
            "hi-IN": "नेटवर्क में दिक्कत है। कुछ सेव नहीं हुआ, फिर कोशिश करें।",
            "en-IN": "Network problem reaching AI service. Nothing was saved; please try again.",
        },
        "empty_transcript": {
            "bn-IN": "দুঃখিত, কিছু শুনতে পাইনি। আবার পরিষ্কার করে বলুন।",
            "hi-IN": "माफ़ कीजिए, कुछ सुनाई नहीं दिया। कृपया फिर से बोलिए।",
            "en-IN": "Sorry, I didn't hear anything. Please speak again.",
        },
        "bad_audio": {
            "bn-IN": "অডিও ফরম্যাট সমর্থিত নয়। আবার চেষ্টা করুন।",
            "hi-IN": "ऑडियो फ़ॉर्मैट समर्थित नहीं है। फिर कोशिश करें।",
            "en-IN": "Unsupported audio format or file too large.",
        },
    }
    return table.get(
        kind,
        {
            "bn-IN": "কিছু একটা সমস্যা হয়েছে। কিছু সেভ হয়নি, আবার চেষ্টা করুন।",
            "hi-IN": "कुछ गड़बड़ हो गई। कुछ सेव नहीं हुआ, फिर कोशिश करें।",
            "en-IN": "Something went wrong. Nothing was saved; please try again.",
        },
    )[lang]
