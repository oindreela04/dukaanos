"""Deterministic, backend-grounded replies in Bengali, Hindi and English.

Every number in a reply comes from a tool result (or from the validated
arguments the shopkeeper just confirmed).  The language model never writes
these sentences, so it cannot invent a balance, a stock level or a total.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from voice_engine.core.money import format_number, format_qty, q2, to_decimal, translate_digits

LANGS = ("bn-IN", "hi-IN", "en-IN")

_UNIT_LABELS: dict[str, dict[str, str]] = {
    "kg": {"bn-IN": "কেজি", "hi-IN": "किलो", "en-IN": "kg"},
    "gram": {"bn-IN": "গ্রাম", "hi-IN": "ग्राम", "en-IN": "gram"},
    "litre": {"bn-IN": "লিটার", "hi-IN": "लीटर", "en-IN": "litre"},
    "ml": {"bn-IN": "মিলিলিটার", "hi-IN": "मिलीलीटर", "en-IN": "ml"},
    "piece": {"bn-IN": "পিস", "hi-IN": "पीस", "en-IN": "piece"},
    "packet": {"bn-IN": "প্যাকেট", "hi-IN": "पैकेट", "en-IN": "packet"},
    "dozen": {"bn-IN": "ডজন", "hi-IN": "दर्जन", "en-IN": "dozen"},
    "box": {"bn-IN": "বাক্স", "hi-IN": "बॉक्स", "en-IN": "box"},
    "bottle": {"bn-IN": "বোতল", "hi-IN": "बोतल", "en-IN": "bottle"},
    "other": {"bn-IN": "একক", "hi-IN": "यूनिट", "en-IN": "unit"},
}

_CATEGORY_LABELS: dict[str, dict[str, str]] = {
    "electricity": {"bn-IN": "বিদ্যুৎ", "hi-IN": "बिजली", "en-IN": "electricity"},
    "rent": {"bn-IN": "দোকান ভাড়া", "hi-IN": "दुकान का किराया", "en-IN": "rent"},
    "transport": {"bn-IN": "যাতায়াত", "hi-IN": "आना-जाना", "en-IN": "transport"},
    "supplies": {"bn-IN": "দোকানের সామগ্রী", "hi-IN": "दुकान का सामान", "en-IN": "supplies"},
    "tea": {"bn-IN": "চা-নাস্তা", "hi-IN": "चाय-नाश्ता", "en-IN": "tea and snacks"},
    "salary": {"bn-IN": "বেতন", "hi-IN": "वेतन", "en-IN": "salary"},
    "repair": {"bn-IN": "মেরামত", "hi-IN": "मरम्मत", "en-IN": "repair"},
    "other": {"bn-IN": "অন্যান্য", "hi-IN": "अन्य", "en-IN": "other"},
}

_MONTHS = {
    "bn-IN": ["জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট", "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর"],
    "hi-IN": ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"],
    "en-IN": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
}

_PERIOD_LABELS = {
    "today": {"bn-IN": "আজ", "hi-IN": "आज", "en-IN": "Today"},
    "yesterday": {"bn-IN": "গতকাল", "hi-IN": "कल", "en-IN": "Yesterday"},
    "this_week": {"bn-IN": "এই সপ্তাহে", "hi-IN": "इस हफ़्ते", "en-IN": "This week"},
    "last_week": {"bn-IN": "গত সপ্তাহে", "hi-IN": "पिछले हफ़्ते", "en-IN": "Last week"},
    "this_month": {"bn-IN": "এই মাসে", "hi-IN": "इस महीने", "en-IN": "This month"},
    "last_month": {"bn-IN": "গত মাসে", "hi-IN": "पिछले महीने", "en-IN": "Last month"},
    "all": {"bn-IN": "এখন পর্যন্ত", "hi-IN": "अब तक", "en-IN": "All time"},
    "custom": {"bn-IN": "সেই দিনে", "hi-IN": "उस दिन", "en-IN": "On that day"},
}

_PLURAL_EN = {"piece", "packet", "box", "bottle", "gram"}


def _t(lang: str, bn: str, hi: str, en: str) -> str:
    if lang == "bn-IN":
        return bn
    if lang == "hi-IN":
        return hi
    return en


def _num(value: Any, lang: str) -> str:
    return format_number(value, lang)


def _qty_unit(qty: Any, unit: str | None, lang: str) -> str:
    u = unit or "piece"
    label = _UNIT_LABELS.get(u, _UNIT_LABELS["piece"]).get(lang, u)
    if lang == "en-IN" and u in _PLURAL_EN:
        d = to_decimal(qty)
        if d is None or d != 1:
            label += "s"
    return f"{format_qty(qty, lang)} {label}"


def _category_label(category: str | None, lang: str) -> str:
    if not category:
        return _t(lang, "অন্যান্য", "अन्य", "other")
    key = category.strip().lower()
    if key in _CATEGORY_LABELS:
        return _CATEGORY_LABELS[key].get(lang, key)
    return category


def _date_label(iso: str | None, lang: str) -> str:
    if not iso:
        return ""
    try:
        d = date.fromisoformat(iso[:10])
    except ValueError:
        return iso
    month = _MONTHS[lang][d.month - 1]
    if lang == "en-IN":
        return f"{d.day} {month}"
    return f"{translate_digits(str(d.day), lang)} {month}"


def _month_label(ym: str | None, lang: str) -> str:
    if not ym:
        return ""
    try:
        y, m = ym.split("-")[:2]
        month = _MONTHS[lang][int(m) - 1]
        year = y if lang == "en-IN" else translate_digits(y, lang)
        return f"{month} {year}"
    except (ValueError, IndexError):
        return ym


def _period_label(period: str | None, lang: str) -> str:
    return _PERIOD_LABELS.get(period or "today", _PERIOD_LABELS["today"]).get(lang, "Today")


class ResponseComposer:
    # ------------------------------------------------------------ confirmation
    def confirmation(
        self,
        tool: str,
        args: dict[str, Any],
        preflight: dict[str, Any] | None,
        lang: str,
        *,
        duplicate_warning: bool = False,
    ) -> str:
        pre = preflight or {}
        if tool == "add_sale":
            return self._confirm_add_sale(args, pre, lang, duplicate_warning)
        if tool == "record_payment":
            return self._confirm_record_payment(args, pre, lang)
        if tool == "add_customer":
            name = args.get("name", "")
            return _t(lang, f"নতুন কাস্টমার {name} যোগ করব?", f"नया ग्राहक {name} जोड़ूँ?", f"Add {name} as a new customer?")
        if tool == "add_product":
            name = args.get("name", "")
            qty = args.get("opening_stock") or "0"
            if to_decimal(qty) and to_decimal(qty) > 0:
                stock = _qty_unit(qty, args.get("unit"), lang)
                return _t(
                    lang,
                    f"নতুন পণ্য {name} যোগ করব? শুরুতে স্টক {stock}।",
                    f"नया सामान {name} जोड़ूँ? शुरुआती स्टॉक {stock}।",
                    f"Add new product {name} with opening stock {stock}?",
                )
            return _t(lang, f"নতুন পণ্য {name} যোগ করব?", f"नया सामान {name} जोड़ूँ?", f"Add new product {name}?")
        if tool == "update_inventory":
            return self._confirm_update_inventory(args, pre, lang)
        if tool == "record_expense":
            cat = _category_label(args.get("category"), lang)
            amt = _num(args.get("amount"), lang)
            return _t(
                lang,
                f"{cat} খরচ হিসেবে {amt} টাকা লিখব?",
                f"{cat} खर्च के रूप में {amt} रुपये दर्ज करूँ?",
                f"Record {amt} rupees as {cat} expense?",
            )
        return self.generic_error(lang)

    def _confirm_add_sale(self, args: dict[str, Any], pre: dict[str, Any], lang: str, duplicate_warning: bool) -> str:
        name = args.get("customer_name")
        total = _num(args["total_amount"], lang)
        paid_dec = q2(args["payment_received"])
        due_dec = q2(args["total_amount"]) - paid_dec
        paid = _num(paid_dec, lang)
        due = _num(due_dec, lang)

        if duplicate_warning:
            return _t(
                lang,
                "একই হিসাবের একটি লেনদেন একটু আগেই সংরক্ষণ হয়েছে। তবুও কি আবার সংরক্ষণ করব?",
                "इसी हिसाब का एक सौदा थोड़ी देर पहले ही सेव हो चुका है। फिर भी दोबारा सेव करूँ?",
                "An identical transaction was saved a few minutes ago. Shall I record this one again anyway?",
            )

        if name and due_dec > 0:
            paid_line = _t(
                lang,
                f"{paid} টাকা পেয়েছেন।" if paid_dec > 0 else "এখনও কোনো টাকা পাননি।",
                f"{paid} रुपये मिले।" if paid_dec > 0 else "अभी कोई पैसा नहीं मिला।",
                f"Received {paid} rupees." if paid_dec > 0 else "No payment received yet.",
            )
            text = _t(
                lang,
                f"{name} নামে {total} টাকার বিক্রি হবে। {paid_line} {due} টাকা বাকি থাকবে। এই লেনদেনটি সংরক্ষণ করব?",
                f"{name} के नाम {total} रुपये की बिक्री दर्ज होगी। {paid_line} {due} रुपये बाकी रहेंगे। यह सौदा सेव कर दूँ?",
                f"I will record a sale of {total} rupees for {name}. {paid_line} {due} rupees will remain due. Shall I record it?",
            )
        elif name:
            text = _t(
                lang,
                f"{name} নামে {total} টাকার বিক্রি হবে। পুরো {total} টাকা পেয়েছেন। এই লেনদেনটি সংরক্ষণ করব?",
                f"{name} के नाम {total} रुपये की बिक्री दर्ज होगी। पूरे {total} रुपये मिले। यह सौदा सेव कर दूँ?",
                f"I will record a sale of {total} rupees for {name}. Full payment of {total} rupees received. Shall I record it?",
            )
        else:
            text = _t(
                lang,
                f"{total} টাকার বিক্রি হবে। পুরো {total} টাকা পেয়েছেন। এটি সংরক্ষণ করব?",
                f"{total} रुपये की बिक्री दर्ज होगी। पूरे {total} रुपये मिले। इसे सेव कर दूँ?",
                f"I will record a walk-in sale of {total} rupees. Full payment received. Shall I record it?",
            )
        if name and pre.get("new_customer"):
            prefix = _t(lang, f"নতুন কাস্টমার {name} যোগ হবে। ", f"नया ग्राहक {name} जुड़ेगा। ", f"New customer {name} will be added. ")
            text = prefix + text
        return text

    def _confirm_record_payment(self, args: dict[str, Any], pre: dict[str, Any], lang: str) -> str:
        name = pre.get("customer_name") or args.get("customer_name", "")
        amt = _num(args.get("amount"), lang)
        before = q2(pre.get("balance_before", "0"))
        after = q2(pre.get("balance_after", "0"))
        if before <= 0:
            return _t(
                lang,
                f"{name} এর কাছে এখন কোনো বাকি নেই। তবুও {amt} টাকা অগ্রিম জমা নেব?",
                f"{name} के पास अभी कोई बाकी नहीं है। फिर भी {amt} रुपये अग्रिम जमा लूँ?",
                f"{name} has no pending balance right now. Still record {amt} rupees as an advance?",
            )
        if after <= 0:
            return _t(
                lang,
                f"{name} এর কাছ থেকে {amt} টাকা জমা নেব? এখন বাকি {_num(before, lang)} টাকা, জমার পরে আর কোনো বাকি থাকবে না।",
                f"{name} से {amt} रुपये जमा लूँ? अभी {_num(before, lang)} रुपये बाकी हैं, जमा के बाद कोई बाकी नहीं रहेगा।",
                f"Record a payment of {amt} rupees from {name}? Current balance is {_num(before, lang)} rupees; nothing will remain due after this.",
            )
        return _t(
            lang,
            f"{name} এর কাছ থেকে {amt} টাকা জমা নেব? এখন বাকি {_num(before, lang)} টাকা, জমার পরে {_num(after, lang)} টাকা থাকবে।",
            f"{name} से {amt} रुपये जमा लूँ? अभी {_num(before, lang)} रुपये बाकी हैं, जमा के बाद {_num(after, lang)} रुपये रहेंगे।",
            f"Record a payment of {amt} rupees from {name}? Current balance is {_num(before, lang)} rupees; after payment it will be {_num(after, lang)} rupees.",
        )

    def _confirm_update_inventory(self, args: dict[str, Any], pre: dict[str, Any], lang: str) -> str:
        name = pre.get("product_name") or args.get("product_name", "")
        unit = pre.get("unit") or "piece"
        prev = pre.get("previous_qty", "0")
        if args.get("new_quantity") is not None:
            new = pre.get("new_qty", args["new_quantity"])
            return _t(
                lang,
                f"{name} এর স্টক {_qty_unit(new, unit, lang)} করে দেব? এখন আছে {_qty_unit(prev, unit, lang)}।",
                f"{name} का स्टॉक {_qty_unit(new, unit, lang)} कर दूँ? अभी {_qty_unit(prev, unit, lang)} है।",
                f"Set {name} stock to {_qty_unit(new, unit, lang)}? It is currently {_qty_unit(prev, unit, lang)}.",
            )
        delta = q2(args.get("delta") or "0")
        amount = abs(delta)
        if delta >= 0:
            return _t(
                lang,
                f"{name} এর স্টকে {_qty_unit(amount, unit, lang)} যোগ করব? এখন আছে {_qty_unit(prev, unit, lang)}।",
                f"{name} के स्टॉक में {_qty_unit(amount, unit, lang)} जोड़ूँ? अभी {_qty_unit(prev, unit, lang)} है।",
                f"Add {_qty_unit(amount, unit, lang)} to {name} stock? Currently {_qty_unit(prev, unit, lang)}.",
            )
        return _t(
            lang,
            f"{name} এর স্টক থেকে {_qty_unit(amount, unit, lang)} কমাব? এখন আছে {_qty_unit(prev, unit, lang)}।",
            f"{name} के स्टॉक से {_qty_unit(amount, unit, lang)} घटाऊँ? अभी {_qty_unit(prev, unit, lang)} है।",
            f"Remove {_qty_unit(amount, unit, lang)} from {name} stock? Currently {_qty_unit(prev, unit, lang)}.",
        )

    # ----------------------------------------------------------------- success
    def success(
        self,
        tool: str,
        data: dict[str, Any],
        lang: str,
        *,
        args: dict[str, Any] | None = None,
        duplicate: bool = False,
    ) -> str:
        text = self._success_text(tool, data, lang)
        if duplicate:
            prefix = _t(lang, "এটি আগেই সংরক্ষণ হয়েছে। ", "यह पहले ही सेव हो चुका है। ", "This was already saved. ")
            return prefix + text
        return text

    def _success_text(self, tool: str, d: dict[str, Any], lang: str) -> str:
        if tool == "add_sale":
            name = d.get("customer_name")
            if not name:
                return _t(
                    lang,
                    f"{_num(d.get('total_amount'), lang)} টাকার বিক্রি সংরক্ষণ হয়েছে।",
                    f"{_num(d.get('total_amount'), lang)} रुपये की बिक्री सेव हो गई।",
                    f"Saved the sale of {_num(d.get('total_amount'), lang)} rupees.",
                )
            prefix = ""
            if d.get("customer_created"):
                prefix = _t(lang, f"নতুন কাস্টমার {name} যোগ হয়েছে। ", f"नया ग्राहक {name} जुड़ गया। ", f"New customer {name} added. ")
            bal = q2(d.get("customer_balance_after") or "0")
            if bal > 0:
                body = _t(
                    lang,
                    f"লেনদেনটি সংরক্ষণ হয়েছে। {name} এর কাছে {_num(bal, lang)} টাকা বাকি।",
                    f"सौदा सेव हो गया। {name} के पास {_num(bal, lang)} रुपये बाकी हैं।",
                    f"Saved. {name} now owes {_num(bal, lang)} rupees.",
                )
            else:
                body = _t(
                    lang,
                    f"লেনদেনটি সংরক্ষণ হয়েছে। {name} এর কাছে আর কোনো বাকি নেই।",
                    f"सौदा सेव हो गया। {name} के पास अब कोई बाकी नहीं है।",
                    f"Saved. {name} has no pending balance.",
                )
            return prefix + body

        if tool == "record_payment":
            name = d.get("customer_name", "")
            amt = _num(d.get("amount"), lang)
            bal = q2(d.get("customer_balance_after") or "0")
            if bal > 0:
                return _t(
                    lang,
                    f"{name} এর কাছ থেকে {amt} টাকা জমা হয়েছে। এখন বাকি {_num(bal, lang)} টাকা।",
                    f"{name} से {amt} रुपये जमा हो गए। अब {_num(bal, lang)} रुपये बाकी हैं।",
                    f"Recorded {amt} rupees from {name}. Balance due is now {_num(bal, lang)} rupees.",
                )
            if bal == 0:
                return _t(
                    lang,
                    f"{name} এর কাছ থেকে {amt} টাকা জমা হয়েছে। এখন কোনো বাকি নেই।",
                    f"{name} से {amt} रुपये जमा हो गए। अब कोई बाकी नहीं है।",
                    f"Recorded {amt} rupees from {name}. No balance remains.",
                )
            adv = _num(-bal, lang)
            return _t(
                lang,
                f"{name} এর কাছ থেকে {amt} টাকা জমা হয়েছে। {adv} টাকা অগ্রিম জমা আছে।",
                f"{name} से {amt} रुपये जमा हो गए। {adv} रुपये अग्रिम जमा हैं।",
                f"Recorded {amt} rupees from {name}. {adv} rupees is now an advance.",
            )

        if tool == "add_customer":
            name = d.get("customer_name", "")
            return _t(lang, f"কাস্টমার {name} যোগ হয়েছে।", f"ग्राहक {name} जुड़ गया।", f"Customer {name} added.")

        if tool == "add_product":
            name = d.get("product_name", "")
            stock = _qty_unit(d.get("stock_qty", "0"), d.get("unit"), lang)
            return _t(
                lang,
                f"পণ্য {name} যোগ হয়েছে। স্টক {stock}।",
                f"सामान {name} जुड़ गया। स्टॉक {stock} है।",
                f"Product {name} added with {stock} in stock.",
            )

        if tool == "update_inventory":
            name = d.get("product_name", "")
            new = _qty_unit(d.get("new_qty", "0"), d.get("unit"), lang)
            text = _t(lang, f"{name} এর স্টক এখন {new}।", f"{name} का स्टॉक अब {new} है।", f"{name} stock is now {new}.")
            if d.get("low_stock"):
                text += _t(lang, " স্টক কম।", " स्टॉक कम है।", " Stock is low.")
            return text

        if tool == "record_expense":
            cat = _category_label(d.get("category"), lang)
            amt = _num(d.get("amount"), lang)
            return _t(
                lang,
                f"{cat} খরচ {amt} টাকা সংরক্ষণ হয়েছে।",
                f"{cat} खर्च {amt} रुपये सेव हो गया।",
                f"Recorded {amt} rupees as {cat} expense.",
            )

        if tool == "get_customer_balance":
            return self._balance_text(d.get("customer_name", ""), d.get("balance", "0"), lang)

        if tool == "get_total_outstanding":
            count = int(d.get("count") or 0)
            if count == 0:
                return _t(lang, "কারও কাছে কোনো বাকি নেই।", "किसी से कोई बाकी नहीं है।", "No outstanding balances.")
            total = _num(d.get("total_outstanding"), lang)
            text = _t(
                lang,
                f"মোট {_num(count, lang)} জনের কাছে {total} টাকা বাকি।",
                f"कुल {_num(count, lang)} लोगों से {total} रुपये बाकी हैं।",
                f"{total} rupees is outstanding across {_num(count, lang)} customers.",
            )
            top = d.get("customers") or []
            if top:
                parts = [
                    _t(lang, f"{c['customer_name']} {_num(c['balance'], lang)} টাকা", f"{c['customer_name']} {_num(c['balance'], lang)} रुपये", f"{c['customer_name']} {_num(c['balance'], lang)} rupees")
                    for c in top[:3]
                ]
                label = _t(lang, "সবচেয়ে বেশি বাকি: ", "सबसे ज़्यादा बाकी: ", "Largest: ")
                text += " " + label + ", ".join(parts) + _t(lang, "।", "।", ".")
            return text

        if tool == "check_inventory":
            product = d.get("product")
            if product:
                name = product.get("product_name", "")
                qty = _qty_unit(product.get("quantity", "0"), product.get("unit"), lang)
                text = _t(lang, f"{name} এর স্টকে {qty} আছে।", f"{name} का स्टॉक {qty} है।", f"{name} has {qty} in stock.")
                if product.get("low_stock"):
                    text += _t(lang, " স্টক কম।", " स्टॉक कम है।", " Stock is low.")
                return text
            products = d.get("products") or []
            if not products:
                return _t(lang, "দোকানে এখন কোনো পণ্যের স্টক নেই।", "दुकान में अभी कोई स्टॉक नहीं है।", "No products in stock yet.")
            parts = [
                f"{p['product_name']} {_qty_unit(p.get('quantity', '0'), p.get('unit'), lang)}" for p in products[:12]
            ]
            more = len(products) - 12
            text = _t(lang, "দোকানে এখন যে পণ্য আছে: ", "दुकान में अभी ये सामान है: ", "Current stock: ") + ", ".join(parts)
            if more > 0:
                text += _t(lang, f" আরও {_num(more, lang)}টি।", f" और {_num(more, lang)}।", f" and {_num(more, lang)} more.")
            return text + _t(lang, "।", "।", ".")

        if tool == "get_low_stock_products":
            products = d.get("products") or []
            if not products:
                return _t(lang, "কোনো পণ্যের স্টক কম নেই।", "किसी सामान का स्टॉक कम नहीं है।", "No products are low on stock.")
            parts = [
                f"{p['product_name']} {_qty_unit(p.get('quantity', '0'), p.get('unit'), lang)}" for p in products[:10]
            ]
            return _t(lang, "কম স্টকের পণ্য: ", "कम स्टॉक वाला सामान: ", "Low stock: ") + ", ".join(parts) + _t(lang, "।", "।", ".")

        if tool == "get_customer_history":
            return self._history_text(d, lang)

        if tool == "get_daily_report":
            return self._daily_report_text(d, lang)

        if tool == "get_monthly_report":
            return self._monthly_report_text(d, lang)

        if tool == "get_product_performance":
            return self._product_performance_text(d, lang)

        if tool == "get_estimated_profit":
            return self._profit_text(d, lang)

        if tool == "get_sales":
            return self._sales_text(d, lang)

        if tool == "get_expenses":
            return self._expenses_text(d, lang)

        return self.generic_error(lang)

    def _balance_text(self, name: str, balance: Any, lang: str) -> str:
        bal = q2(balance)
        if bal > 0:
            return _t(
                lang,
                f"{name} এর কাছে {_num(bal, lang)} টাকা বাকি।",
                f"{name} के पास {_num(bal, lang)} रुपये बाकी हैं।",
                f"{name} owes {_num(bal, lang)} rupees.",
            )
        if bal == 0:
            return _t(
                lang,
                f"{name} এর কাছে কোনো বাকি নেই।",
                f"{name} के पास कोई बाकी नहीं है।",
                f"{name} has no pending balance.",
            )
        return _t(
            lang,
            f"{name} এর কাছে {_num(-bal, lang)} টাকা অগ্রিম জমা আছে।",
            f"{name} के पास {_num(-bal, lang)} रुपये अग्रिम जमा हैं।",
            f"{name} has an advance of {_num(-bal, lang)} rupees.",
        )

    def _history_text(self, d: dict[str, Any], lang: str) -> str:
        name = d.get("customer_name", "")
        entries = d.get("entries") or []
        if not entries:
            return _t(
                lang,
                f"{name} এর নামে এখনো কোনো লেনদেন নেই।",
                f"{name} के नाम कोई लेनदेन नहीं है।",
                f"No transactions recorded for {name} yet.",
            )
        parts: list[str] = []
        for e in entries[:3]:
            day = _date_label(e.get("date"), lang)
            if e.get("type") == "sale":
                amt = _num(e.get("total_amount"), lang)
                parts.append(_t(lang, f"{day} বিক্রি {amt} টাকা", f"{day} बिक्री {amt} रुपये", f"{day} sale {amt} rupees"))
            else:
                amt = _num(e.get("amount"), lang)
                parts.append(_t(lang, f"{day} জমা {amt} টাকা", f"{day} जमा {amt} रुपये", f"{day} payment {amt} rupees"))
        joined = ", ".join(parts)
        text = _t(
            lang,
            f"{name} এর শেষ {_num(len(parts), lang)}টি লেনদেন: {joined}।",
            f"{name} के पिछले {_num(len(parts), lang)} लेनदेन: {joined}।",
            f"Recent transactions for {name}: {joined}.",
        )
        return text + " " + self._balance_text(name, d.get("balance", "0"), lang)

    def _daily_report_text(self, d: dict[str, Any], lang: str) -> str:
        day = _date_label(d.get("date"), lang)
        sales = _num(d.get("sales_total"), lang)
        count = _num(d.get("sales_count", 0), lang)
        credit = _num(d.get("credit_given"), lang)
        collected = _num(d.get("total_collected"), lang)
        exp = _num(d.get("expenses_total"), lang)
        out = _num(d.get("outstanding_total"), lang)
        return _t(
            lang,
            f"আজ {day} পর্যন্ত বিক্রি {sales} টাকা, {count}টি লেনদেন। বাকি গেছে {credit} টাকা। মোট আদায় {collected} টাকা। খরচ {exp} টাকা। দোকানের মোট বাকি {out} টাকা।",
            f"आज {day} तक बिक्री {sales} रुपये, {count} सौदे। उधार गया {credit} रुपये। कुल वसूली {collected} रुपये। खर्च {exp} रुपये। कुल बाकी {out} रुपये।",
            f"Today, {day}: sales {sales} rupees from {count} transactions. Credit given {credit} rupees. Total collected {collected} rupees. Expenses {exp} rupees. Total outstanding {out} rupees.",
        )

    def _monthly_report_text(self, d: dict[str, Any], lang: str) -> str:
        month = _month_label(d.get("month"), lang)
        sales = _num(d.get("sales_total"), lang)
        count = _num(d.get("sales_count", 0), lang)
        exp = _num(d.get("expenses_total"), lang)
        collected = _num(d.get("total_collected"), lang)
        out = _num(d.get("outstanding_total"), lang)
        return _t(
            lang,
            f"{month} মাসে বিক্রি {sales} টাকা, {count}টি লেনদেন। খরচ {exp} টাকা। মোট আদায় {collected} টাকা। দোকানের মোট বাকি {out} টাকা।",
            f"{month} में बिक्री {sales} रुपये, {count} सौदे। खर्च {exp} रुपये। कुल वसूली {collected} रुपये। कुल बाकी {out} रुपये।",
            f"In {month}: sales {sales} rupees from {count} transactions, expenses {exp} rupees, collected {collected} rupees, total outstanding {out} rupees.",
        )

    def _product_performance_text(self, d: dict[str, Any], lang: str) -> str:
        products = d.get("products") or []
        period = _period_label(d.get("period"), lang)
        if not d.get("has_item_data") or not products:
            return _t(
                lang,
                "পণ্য অনুযায়ী বিক্রির হিসাব এখনো নেই।",
                "सामान के हिसाब से बिक्री का डेटा अभी नहीं है।",
                "No item-level sales data yet.",
            )
        parts = [
            _t(
                lang,
                f"{p['product_name']} {_qty_unit(p.get('quantity', '0'), p.get('unit'), lang)}, {_num(p.get('revenue'), lang)} টাকা",
                f"{p['product_name']} {_qty_unit(p.get('quantity', '0'), p.get('unit'), lang)}, {_num(p.get('revenue'), lang)} रुपये",
                f"{p['product_name']} {_qty_unit(p.get('quantity', '0'), p.get('unit'), lang)}, {_num(p.get('revenue'), lang)} rupees",
            )
            for p in products[:5]
        ]
        joined = ", ".join(parts)
        return _t(
            lang,
            f"{period} সবচেয়ে বেশি বিক্রি: {joined}।",
            f"{period} सबसे ज़्यादा बिका: {joined}।",
            f"Top sellers — {period.lower()}: {joined}.",
        )

    def _profit_text(self, d: dict[str, Any], lang: str) -> str:
        profit = q2(d.get("estimated_profit") or "0")
        sales = _num(d.get("sales_total"), lang)
        cogs = _num(d.get("cogs"), lang)
        exp = _num(d.get("expenses_total"), lang)
        if profit >= 0:
            head = _t(
                lang,
                f"আনুমানিক লাভ {_num(profit, lang)} টাকা।",
                f"अनुमानित मुनाफ़ा {_num(profit, lang)} रुपये।",
                f"Estimated profit is {_num(profit, lang)} rupees.",
            )
        else:
            head = _t(
                lang,
                f"আনুমানিক ক্ষতি {_num(-profit, lang)} টাকা।",
                f"अनुमानित घाटा {_num(-profit, lang)} रुपये।",
                f"Estimated loss is {_num(-profit, lang)} rupees.",
            )
        body = _t(
            lang,
            f" বিক্রি {sales} টাকা, পণ্যের খরচ {cogs} টাকা, দোকানের খরচ {exp} টাকা।",
            f" बिक्री {sales} रुपये, सामान की लागत {cogs} रुपये, दुकान का खर्च {exp} रुपये।",
            f" Sales {sales} rupees, cost of goods {cogs} rupees, shop expenses {exp} rupees.",
        )
        note = ""
        if not d.get("has_complete_cost_data"):
            note = _t(
                lang,
                " কিছু পণ্যের ক্রয়মূল্য নেই, তাই হিসাব আনুমানিক।",
                " कुछ सामान की लागत दर्ज नहीं है, इसलिए हिसाब अनुमानित है।",
                " Some products have no purchase price, so this is an estimate.",
            )
        return head + body + note

    def _sales_text(self, d: dict[str, Any], lang: str) -> str:
        period = _period_label(d.get("period"), lang)
        count = int(d.get("count") or 0)
        if count == 0:
            return _t(
                lang,
                f"{period} কোনো বিক্রি নেই।",
                f"{period} कोई बिक्री नहीं है।",
                f"{period}: no sales recorded.",
            )
        total = _num(d.get("total_amount"), lang)
        paid = _num(d.get("payment_received"), lang)
        due = _num(d.get("amount_due"), lang)
        return _t(
            lang,
            f"{period} {_num(count, lang)}টি বিক্রি হয়েছে, মোট {total} টাকা। {paid} টাকা পেয়েছেন, {due} টাকা বাকি গেছে।",
            f"{period} {_num(count, lang)} सौदे हुए, कुल {total} रुपये। {paid} रुपये मिले, {due} रुपये उधार गए।",
            f"{period}: {_num(count, lang)} sales totalling {total} rupees. Received {paid} rupees, {due} rupees on credit.",
        )

    def _expenses_text(self, d: dict[str, Any], lang: str) -> str:
        period = _period_label(d.get("period"), lang)
        count = int(d.get("count") or 0)
        if count == 0:
            return _t(
                lang,
                f"{period} কোনো খরচ নেই।",
                f"{period} कोई खर्च नहीं है।",
                f"{period}: no expenses recorded.",
            )
        total = _num(d.get("total_amount"), lang)
        head = _t(
            lang,
            f"{period} মোট খরচ {total} টাকা, {_num(count, lang)}টি এন্ট্রি।",
            f"{period} कुल खर्च {total} रुपये, {_num(count, lang)} एंट्री।",
            f"{period}: total expenses {total} rupees across {_num(count, lang)} entries.",
        )
        by_cat = d.get("by_category") or []
        if by_cat:
            parts = [
                f"{_category_label(c['category'], lang)} {_num(c['amount'], lang)}"
                for c in by_cat[:3]
            ]
            head += " " + ", ".join(parts) + _t(lang, "।", "।", ".")
        return head

    # ----------------------------------------------------------- clarifications
    def clarification(self, code: str, lang: str, data: dict[str, Any] | None = None) -> str:
        d = data or {}
        if code == "MISSING_TOTAL_AMOUNT":
            return _t(lang, "কত টাকার বিক্রি, অঙ্কটা একটু বলবেন?", "कितने रुपये की बिक्री हुई? रकम बताइए।", "What was the sale amount?")
        if code == "MISSING_PAYMENT_INFO":
            total = _num(d.get("total_amount"), lang)
            name = d.get("customer_name")
            if name:
                return _t(
                    lang,
                    f"{name} কি পুরো {total} টাকা দিয়েছে, নাকি কিছু টাকা বাকি আছে?",
                    f"{name} ने पूरे {total} रुपये दिए, या कुछ बाकी है?",
                    f"Has {name} paid the full {total} rupees, or is some amount still due?",
                )
            return _t(
                lang,
                f"পুরো {total} টাকা দিয়েছে, নাকি কিছু টাকা বাকি আছে?",
                f"पूरे {total} रुपये दिए, या कुछ बाकी है?",
                f"Has the full {total} rupees been paid, or is some amount still due?",
            )
        if code == "MISSING_PAYMENT_AMOUNT":
            return _t(lang, "কত টাকা দিয়েছে?", "कितने रुपये दिए?", "How much was paid?")
        if code == "MISSING_CUSTOMER_NAME":
            due = _num(d.get("amount_due"), lang)
            return _t(
                lang,
                f"বাকি {due} টাকা কার নামে লিখব? কাস্টমারের নাম বলুন।",
                f"{due} रुपये बाकी किसके नाम दर्ज करूँ? ग्राहक का नाम बताइए।",
                f"Whose name should I record the {due} rupees due under?",
            )
        if code == "MISSING_CUSTOMER_NAME_FOR_PAYMENT":
            return _t(lang, "কার কাছ থেকে টাকা জমা নেব? নাম বলুন।", "किससे पैसे जमा लूँ? नाम बताइए।", "Who is making the payment?")
        if code == "MISSING_CUSTOMER_NAME_FOR_BALANCE":
            return _t(lang, "কার বাকি জানতে চান? নাম বলুন।", "किसका बाकी जानना है? नाम बताइए।", "Whose balance would you like to check?")
        if code == "MISSING_EXPENSE_AMOUNT":
            return _t(lang, "কত টাকার খরচ?", "कितने रुपये का खर्च?", "What was the expense amount?")
        if code == "MISSING_EXPENSE_CATEGORY":
            return _t(
                lang,
                "কোন খরচ? যেমন বিদ্যুৎ, ভাড়া, বা যাতায়াত।",
                "किस चीज़ का खर्च? जैसे बिजली, किराया या आना-जाना।",
                "What was the expense for? For example electricity, rent or transport.",
            )
        if code == "MISSING_PRODUCT_NAME":
            return _t(lang, "কোন পণ্যের কথা বলছেন?", "किस सामान की बात है?", "Which product do you mean?")
        if code == "MISSING_QUANTITY":
            return _t(lang, "কত পরিমাণ?", "कितनी मात्रा?", "How much quantity?")
        if code == "MISSING_STOCK_MODE":
            name = d.get("product_name", "")
            qty = _qty_unit(d.get("quantity", "0"), d.get("unit"), lang)
            return _t(
                lang,
                f"{name} এর স্টক {qty} করে দেব, নাকি {qty} বাড়াব?",
                f"{name} का स्टॉक {qty} कर दूँ या {qty} बढ़ाऊँ?",
                f"Should I set {name} stock to {qty}, or add {qty} to it?",
            )
        if code == "MISSING_ITEM_QUANTITY":
            name = d.get("product_name", "")
            return _t(lang, f"{name} কত পরিমাণ নিয়েছে?", f"{name} कितनी मात्रा में लिया?", f"How much {name} was sold?")
        if code == "MISSING_CUSTOMER_FOR_ADD":
            return _t(lang, "নতুন কাস্টমারের নাম বলুন।", "नए ग्राहक का नाम बताइए।", "What is the new customer's name?")
        if code == "MISSING_PRODUCT_FOR_ADD":
            return _t(lang, "নতুন পণ্যের নাম বলুন।", "नए सामान का नाम बताइए।", "What is the new product's name?")
        if code == "INVALID_AMOUNT":
            return _t(lang, "টাকার অঙ্কটা একটু পরিষ্কার করে বলবেন?", "रकम थोड़ी साफ़ बताइए?", "Could you say the amount again?")
        if code == "PAYMENT_EXCEEDS_TOTAL":
            total = _num(d.get("total_amount"), lang)
            paid = _num(d.get("payment_received"), lang)
            return _t(
                lang,
                f"দেওয়া টাকা {paid} টাকা, বিক্রি {total} টাকা। হিসাব মিলছে না। আবার বলবেন?",
                f"दिए गए {paid} रुपये, बिक्री {total} रुपये। हिसाब मेल नहीं खा रहा। फिर बताइए?",
                f"Payment of {paid} rupees is more than the sale of {total} rupees. Please say it again.",
            )
        if code == "ITEMS_TOTAL_MISMATCH":
            total = _num(d.get("total_amount"), lang)
            items_total = _num(d.get("items_total"), lang)
            return _t(
                lang,
                f"জিনিসের হিসাবে মোট {items_total} টাকা হচ্ছে, আপনি বলেছেন {total} টাকা। কোনটা ঠিক?",
                f"सामान के हिसाब से {items_total} रुपये बन रहे हैं, आपने {total} रुपये कहे। कौन सा सही है?",
                f"The items add up to {items_total} rupees, but you said {total} rupees. Which is correct?",
            )
        if code == "INVALID_DATE":
            return _t(
                lang,
                "তারিখটা ঠিক বুঝতে পারিনি। আজকের তারিখ ধরব?",
                "तारीख ठीक से समझ नहीं आई। आज की तारीख मान लूँ?",
                "I could not understand the date. Should I use today's date?",
            )
        return _t(lang, "একটু পরিষ্কার করে বলবেন?", "थोड़ा साफ़ बताइए?", "Could you say that a little more clearly?")

    # -------------------------------------------------------------- tool errors
    def tool_error(self, tool: str, error: Any, lang: str, *, args: dict[str, Any] | None = None) -> str:
        code = getattr(error, "code", "BACKEND_ERROR")
        details = getattr(error, "details", None) or {}
        a = args or {}
        if code == "CUSTOMER_NOT_FOUND":
            name = details.get("customer_name") or a.get("customer_name") or ""
            text = _t(
                lang,
                f"{name} নামে কোনো কাস্টমার খুঁজে পাইনি। নামটা আবার বলবেন?",
                f"{name} नाम का कोई ग्राहक नहीं मिला। नाम फिर बताइए?",
                f"I could not find a customer named {name}. Could you say the name again?",
            )
            suggestions = details.get("suggestions") or []
            if suggestions:
                s = suggestions[0]
                text += _t(lang, f" আপনি কি {s} বলতে চেয়েছেন?", f" क्या आप {s} की बात कर रहे हैं?", f" Did you mean {s}?")
            return text
        if code == "PRODUCT_NOT_FOUND":
            name = details.get("product_name") or a.get("product_name") or ""
            text = _t(
                lang,
                f"{name} নামে কোনো পণ্য স্টকে নেই। আগে পণ্যটি যোগ করতে হবে।",
                f"{name} नाम का कोई सामान स्टॉक में नहीं है। पहले सामान जोड़ना होगा।",
                f"I could not find a product named {name} in stock. It needs to be added first.",
            )
            suggestions = details.get("suggestions") or []
            if suggestions:
                s = suggestions[0]
                text += _t(lang, f" আপনি কি {s} বলতে চেয়েছেন?", f" क्या आप {s} की बात कर रहे हैं?", f" Did you mean {s}?")
            return text
        if code == "INSUFFICIENT_STOCK":
            name = details.get("product_name") or a.get("product_name") or ""
            unit = details.get("unit") or "piece"
            avail = _qty_unit(details.get("available", "0"), unit, lang)
            req = _qty_unit(details.get("requested", "0"), unit, lang)
            return _t(
                lang,
                f"{name} এর স্টকে মাত্র {avail} আছে। {req} দেওয়া যাবে না।",
                f"{name} के स्टॉक में सिर्फ़ {avail} है। {req} नहीं दे सकते।",
                f"Only {avail} of {name} is in stock. I cannot record {req}.",
            )
        if code == "CUSTOMER_EXISTS":
            name = details.get("customer_name") or a.get("name") or ""
            return _t(
                lang,
                f"{name} আগে থেকেই কাস্টমারের তালিকায় আছে।",
                f"{name} पहले से ग्राहकों की सूची में है।",
                f"{name} is already in the customer list.",
            )
        if code == "PRODUCT_EXISTS":
            name = details.get("product_name") or a.get("name") or ""
            return _t(
                lang,
                f"{name} আগে থেকেই পণ্যের তালিকায় আছে।",
                f"{name} पहले से सामान की सूची में है।",
                f"{name} is already in the product list.",
            )
        if code == "CUSTOMER_REQUIRED":
            return _t(
                lang,
                "বাকি টাকা কার নামে লিখব? কাস্টমারের নাম বলুন।",
                "बाकी पैसा किसके नाम दर्ज करूँ? ग्राहक का नाम बताइए।",
                "Whose name should I record the pending amount under?",
            )
        if code == "INVALID_ARGUMENTS":
            return _t(
                lang,
                "তথ্যগুলো ঠিকমতো মেলেনি। আবার বলবেন?",
                "जानकारी ठीक से मेल नहीं खाई। फिर बताइए?",
                "Some details did not match. Could you say it again?",
            )
        return self.generic_error(lang)

    # ------------------------------------------------------------------- misc
    def help(self, lang: str) -> str:
        return _t(
            lang,
            'আপনি সহজ কথায় বলতে পারেন। যেমন — "Rahul কে ৫০০ টাকার মাল বিক্রি করেছি, ২০০ টাকা দিয়েছে", '
            '"Rahul এর কাছে কত বাকি", "চিনির স্টক কত", "২৫০ টাকা বিদ্যুৎ খরচ", "আজকের বিক্রি কত"।',
            'आप आसान भाषा में बोल सकते हैं। जैसे — "Rahul को 500 रुपये का सामान बेचा, 200 रुपये दिए", '
            '"Rahul के पास कितना बाकी है", "चीनी का स्टॉक कितना है", "250 रुपये बिजली खर्च", "आज की बिक्री कितनी है"।',
            'You can speak naturally. For example — "Sold goods worth 500 rupees to Rahul, he paid 200", '
            '"How much does Rahul owe?", "How much sugar is in stock?", "Record 250 rupees for electricity", '
            '"What were today\'s sales?"',
        )

    def unknown(self, lang: str) -> str:
        return _t(
            lang,
            "দুঃখিত, আমি ঠিক বুঝতে পারিনি। একটু অন্যভাবে বলবেন?",
            "माफ़ कीजिए, ठीक से समझ नहीं आया। थोड़ा अलग तरीके से बताइए?",
            "Sorry, I did not understand that. Could you say it another way?",
        )

    def cancelled(self, lang: str) -> str:
        return _t(lang, "ঠিক আছে, বাতিল করলাম।", "ठीक है, रद्द कर दिया।", "Okay, cancelled.")

    def no_pending(self, lang: str) -> str:
        return _t(
            lang,
            "এখন সংরক্ষণের মতো কিছু নেই। নতুন কিছু বলুন।",
            "अभी सेव करने के लिए कुछ नहीं है। नई बात बताइए।",
            "There is nothing waiting to be saved right now.",
        )

    def expired(self, lang: str) -> str:
        return _t(
            lang,
            "আগের কথাটা সময় পেরিয়ে গেছে। আবার বলবেন?",
            "पिछली बात का समय निकल गया। फिर से बताइए?",
            "That request has expired. Please say it again.",
        )

    def unsupported_language(self) -> str:
        return "I can understand Bengali, Hindi and English. Please tell me your request in one of these languages."

    def stt_failed(self, lang: str) -> str:
        return _t(
            lang,
            "আপনার কথা ঠিকমতো শোনা যায়নি। একটু জোরে, আবার বলবেন?",
            "आपकी बात ठीक से सुनाई नहीं दी। थोड़ा ज़ोर से फिर बताइए?",
            "I could not hear that clearly. Please say it again.",
        )

    def llm_failed(self, lang: str) -> str:
        return _t(
            lang,
            "দুঃখিত, এই মুহূর্তে আমি বুঝতে পারছি না। একটু পরে আবার বলবেন?",
            "माफ़ कीजिए, अभी समझ नहीं पा रहा। थोड़ी देर बाद फिर बताइए?",
            "Sorry, I cannot process that right now. Please try again in a moment.",
        )

    def generic_error(self, lang: str) -> str:
        return _t(
            lang,
            "দুঃখিত, কিছু একটা সমস্যা হয়েছে। কিছুই সংরক্ষণ হয়নি। আবার চেষ্টা করবেন?",
            "माफ़ कीजिए, कुछ गड़बड़ हो गई। कुछ भी सेव नहीं हुआ। फिर कोशिश करें?",
            "Sorry, something went wrong. Nothing was saved. Please try again.",
        )

    def restarted(self, lang: str) -> str:
        return _t(
            lang,
            "চলুন, নতুন করে শুরু করি। কী করতে চান বলুন।",
            "चलिए, फिर से शुरू करते हैं। क्या करना है बताइए।",
            "Let's start again. Tell me what you need.",
        )
