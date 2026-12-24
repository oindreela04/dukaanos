"""End-to-end multilingual voice pipeline:
Audio/Text -> Saaras STT -> Intent Extraction (sarvam-105b) -> Deterministic Validation
-> Confirmation Gate (when needed) -> Business Tool Execution -> DB Read-back -> Reply -> Bulbul TTS.
"""
import hashlib
import json
import logging
import re
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import (
    Conversation,
    ConversationMessage,
    Customer,
    Expense,
    Payment,
    Product,
    Sale,
    Shop,
    TTSCache,
    User,
    utcnow,
)
from ..money import MoneyError, fmt_rupees_human, paise_to_str, to_milli, to_paise
from ..schemas import iso
from . import business_tools as bt
from . import intent_parser, replies
from .sarvam_service import SarvamClient, SarvamError

log = logging.getLogger("dukaanos.voice")

ALLOWED_AUDIO_EXT = {".webm", ".ogg", ".opus", ".wav", ".mp3", ".m4a", ".mp4", ".aac", ".flac"}
ALLOWED_AUDIO_CT = {
    "audio/webm", "video/webm", "audio/ogg", "audio/opus", "audio/wav", "audio/x-wav",
    "audio/mpeg", "audio/mp3", "audio/mp4", "audio/m4a", "audio/x-m4a", "audio/aac", "audio/flac",
    "application/octet-stream",
}

_YES_WORDS = {
    "yes", "yeah", "yep", "ok", "okay", "confirm", "save", "correct", "right", "sure",
    "হ্যাঁ", "হাঁ", "ঠিক আছে", "হুম", "করো", "সেভ করো", "haan", "ha", "han", "theek hai",
    "हाँ", "हां", "जी", "ठीक है", "सेव करो", "सही है",
}
_NO_WORDS = {
    "no", "nope", "cancel", "stop", "wrong", "don't", "dont",
    "না", "বাতিল", "থাক", "ভুল", "na", "nahi", "nahin", "mat", "cancel karo",
    "नहीं", "ना", "रद्द", "गलत", "मत करो",
}


def _detect_script_lang(text: str, fallback: str) -> str:
    if any("\u0980" <= ch <= "\u09ff" for ch in text):
        return "bn-IN"
    if any("\u0900" <= ch <= "\u097f" for ch in text):
        return "hi-IN"
    return replies.pick_lang(fallback)


def _match_yes_no(text: str) -> str | None:
    clean = re.sub(r"[।.,!?]+", "", text.strip().lower()).strip()
    if clean in _YES_WORDS:
        return "confirm"
    if clean in _NO_WORDS:
        return "cancel"
    return None


def _fingerprint(shop_id: int, intent: str, payload: dict) -> str:
    raw = json.dumps({"s": shop_id, "i": intent, "p": payload}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _recent_duplicate(db: Session, shop_id: int, fp: str, window_s: int) -> bool:
    cutoff = utcnow() - timedelta(seconds=window_s)
    if db.scalar(select(Sale.id).where(Sale.shop_id == shop_id, Sale.fingerprint == fp, Sale.created_at >= cutoff)):
        return True
    if db.scalar(select(Payment.id).where(Payment.shop_id == shop_id, Payment.fingerprint == fp, Payment.created_at >= cutoff)):
        return True
    if db.scalar(select(Expense.id).where(Expense.shop_id == shop_id, Expense.fingerprint == fp, Expense.created_at >= cutoff)):
        return True
    return False


async def synthesize_with_cache(
    db: Session, sarvam: SarvamClient, text: str, lang: str
) -> tuple[str | None, int | None, str | None]:
    """Return (audio_b64, tts_ms, tts_error). Uses DB cache to save Sarvam credits."""
    if not text.strip():
        return None, None, None
    h = hashlib.sha256(f"{lang}:{sarvam.speaker_for(lang)}:{text}".encode("utf-8")).hexdigest()
    cached = db.get(TTSCache, h)
    if cached:
        return cached.audio_b64, 0, None
    try:
        res = await sarvam.speak(text, lang)
        db.add(TTSCache(hash=h, language=lang, text=text, audio_b64=res.audio_b64))
        db.commit()
        return res.audio_b64, res.ms, None
    except SarvamError as e:
        log.warning("TTS failed (%s): %s", e.kind, e)
        return None, None, str(e)


def _get_or_create_conversation(
    db: Session, shop: Shop, user: User, conversation_id: int | None, lang: str
) -> Conversation:
    if conversation_id is not None:
        conv = db.scalar(
            select(Conversation).where(Conversation.id == conversation_id, Conversation.shop_id == shop.id)
        )
        if conv:
            return conv
    conv = Conversation(shop_id=shop.id, user_id=user.id, language=lang)
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


def _check_pending_active(conv: Conversation) -> dict | None:
    pa = conv.pending_action
    if not pa:
        return None
    try:
        exp = datetime.fromisoformat(pa["expires_at"].replace("Z", ""))
        if exp < utcnow():
            return None
    except Exception:
        return None
    return pa


# ===========================================================================
# DETERMINISTIC VALIDATION & PLANNING FOR EACH INTENT
# ===========================================================================
def _plan_intent(
    db: Session, shop: Shop, intent: str, args: dict, lang: str
) -> dict:
    """Validate LLM-extracted intent arguments deterministically.

    Returns one of:
    - {"kind": "execute", "intent": ..., "plan": ..., "confirm_reasons": [...], "summary": "..."}
    - {"kind": "clarify", "question": "..."}
    """
    settings = get_settings()
    large_paise = settings.large_amount_confirm * 100

    if intent == "unknown_intent" or intent not in intent_parser.SUPPORTED_INTENTS:
        q = (args.get("clarification_question") or "").strip()
        if not q:
            q = {
                "bn-IN": "ঠিক বুঝতে পারিনি। বিক্রি, বাকি, জমা, স্টক বা খরচ সম্পর্কে বলুন।",
                "hi-IN": "ठीक से समझ नहीं आया। बिक्री, उधार, जमा, स्टॉक या खर्च के बारे में बोलिए।",
                "en-IN": "I didn't quite catch that. Tell me about a sale, payment, customer balance, stock, or expense.",
            }[lang]
        return {"kind": "clarify", "question": q}

    # --- READ INTENTS (never need confirmation) ---
    if intent in ("get_daily_report", "get_monthly_report", "get_product_performance", "check_inventory", "get_customer_balance"):
        return {"kind": "execute", "intent": intent, "plan": args, "confirm_reasons": [], "summary": ""}

    # --- WRITE INTENTS ---
    reasons: list[str] = []
    if (args.get("ambiguity_note") or "").strip():
        reasons.append(
            {
                "bn-IN": "কিছুটা অস্পষ্ট লাগল।",
                "hi-IN": "थोड़ा अस्पष्ट लगा।",
                "en-IN": "Something sounded ambiguous.",
            }[lang]
        )

    try:
        if intent == "add_sale":
            raw_items = args.get("items") or []
            total_arg = to_paise(args.get("total_amount"), allow_zero=True)
            if not raw_items and total_arg and total_arg > 0:
                raw_items = [{"name": "goods", "quantity": "1", "line_total": paise_to_str(total_arg)}]
            if not raw_items:
                return {
                    "kind": "clarify",
                    "question": {
                        "bn-IN": "কোন জিনিস কত টাকায় বিক্রি হলো?",
                        "hi-IN": "कौन सा सामान कितने रुपये में बिका?",
                        "en-IN": "What items were sold and for how much?",
                    }[lang],
                }
            norm_items = []
            computed_total = 0
            for it in raw_items:
                name = (it.get("name") or "").strip()
                if not name:
                    continue
                qty_m = to_milli(it.get("quantity") or "1", allow_zero=False)
                up = to_paise(it.get("unit_price"), allow_zero=True)
                lt = to_paise(it.get("line_total"), allow_zero=True)
                prod = bt.resolve_product(db, shop.id, name, it.get("name_en"))
                if up is None and lt is None:
                    if prod and prod.selling_price_paise is not None:
                        up = prod.selling_price_paise
                    elif len(raw_items) == 1 and total_arg and total_arg > 0:
                        lt = total_arg
                    else:
                        return {
                            "kind": "clarify",
                            "question": {
                                "bn-IN": f"{name}-এর দাম কত ছিল?",
                                "hi-IN": f"{name} का दाम कितना था?",
                                "en-IN": f"What was the price of {name}?",
                            }[lang],
                        }
                if lt is None:
                    from ..money import line_total_paise
                    lt = line_total_paise(qty_m, up)
                computed_total += lt
                norm_items.append({
                    "product_id": prod.id if prod else None,
                    "name": prod.name if prod else name,
                    "name_en": it.get("name_en"),
                    "quantity": str(it.get("quantity") or "1"),
                    "unit": it.get("unit") or (prod.unit if prod else None),
                    "unit_price": paise_to_str(up) if up is not None else None,
                    "line_total": paise_to_str(lt),
                })
            if not norm_items or computed_total <= 0:
                return {
                    "kind": "clarify",
                    "question": {
                        "bn-IN": "বিক্রির টাকার অঙ্ক কত?",
                        "hi-IN": "बिक्री की रकम कितनी है?",
                        "en-IN": "What was the total sale amount?",
                    }[lang],
                }

            paid_paise = to_paise(args.get("amount_paid"), allow_zero=True)
            if paid_paise is None:
                paid_paise = computed_total
            if paid_paise > computed_total:
                return {
                    "kind": "clarify",
                    "question": {
                        "bn-IN": "জমা টাকা বিক্রির মোট টাকার চেয়ে বেশি হতে পারে না। সঠিক অঙ্ক বলুন।",
                        "hi-IN": "जमा रकम कुल बिक्री से ज़्यादा नहीं हो सकती। सही रकम बताइए।",
                        "en-IN": "Amount paid cannot be more than the sale total. Please confirm the numbers.",
                    }[lang],
                }

            cname = (args.get("customer_name") or "").strip()
            cname_en = (args.get("customer_name_en") or "").strip() or None
            cid = None
            if paid_paise < computed_total and not cname:
                return {
                    "kind": "clarify",
                    "question": {
                        "bn-IN": "বাকিটা কোন গ্রাহকের খাতায় লিখব?",
                        "hi-IN": "उधार किस ग्राहक के खाते में लिखूँ?",
                        "en-IN": "Which customer should I record the remaining balance under?",
                    }[lang],
                }
            if cname:
                res = bt.resolve_customer(db, shop.id, cname, cname_en)
                if res["status"] == "exact":
                    cid = res["customer"].id
                    cname = res["customer"].name
                elif res["status"] == "similar":
                    cand = res["candidates"][0]
                    cid = cand.id
                    cname = cand.name
                    reasons.append(
                        {
                            "bn-IN": f"আপনি কি {cand.name}-এর কথা বলছেন?",
                            "hi-IN": f"क्या आप {cand.name} की बात कर रहे हैं?",
                            "en-IN": f"Did you mean existing customer {cand.name}?",
                        }[lang]
                    )

            if computed_total > large_paise:
                reasons.append(
                    {"bn-IN": "অঙ্কটা বেশ বড়।", "hi-IN": "रकम काफी बड़ी है।", "en-IN": "That is a large amount."}[lang]
                )

            plan = {
                "items_in": norm_items,
                "customer_id": cid,
                "customer_name": cname or None,
                "customer_alias": cname_en,
                "amount_paid": paise_to_str(paid_paise),
                "payment_method": args.get("payment_method") or "cash",
                "note": args.get("note"),
            }
            fp = _fingerprint(shop.id, intent, plan)
            plan["fingerprint"] = fp
            if _recent_duplicate(db, shop.id, fp, settings.duplicate_window_s):
                reasons.append(
                    {
                        "bn-IN": "এটা একটু আগেই লেখা হয়েছে মনে হচ্ছে।",
                        "hi-IN": "यह अभी-अभी दर्ज हुआ लगता है।",
                        "en-IN": "This looks like a duplicate of a recent entry.",
                    }[lang]
                )
            due_p = computed_total - paid_paise
            summary = {
                "bn-IN": f"{(cname + ': ') if cname else ''}বিক্রি ₹{fmt_rupees_human(computed_total)}, জমা ₹{fmt_rupees_human(paid_paise)}, বাকি ₹{fmt_rupees_human(due_p)}।",
                "hi-IN": f"{(cname + ': ') if cname else ''}बिक्री ₹{fmt_rupees_human(computed_total)}, जमा ₹{fmt_rupees_human(paid_paise)}, बाकी ₹{fmt_rupees_human(due_p)}।",
                "en-IN": f"{(cname + ': ') if cname else ''}Sale ₹{fmt_rupees_human(computed_total)}, paid ₹{fmt_rupees_human(paid_paise)}, due ₹{fmt_rupees_human(due_p)}.",
            }[lang]
            if shop.voice_confirm_mode == "always" and not reasons:
                reasons.append({"bn-IN": "নিশ্চিত করুন।", "hi-IN": "पुष्टि करें।", "en-IN": "Please confirm."}[lang])
            return {"kind": "execute", "intent": intent, "plan": plan, "confirm_reasons": reasons, "summary": summary}

        if intent == "record_payment":
            amt = to_paise(args.get("amount"), allow_zero=False)
            cname = (args.get("customer_name") or "").strip()
            if not cname:
                return {
                    "kind": "clarify",
                    "question": {
                        "bn-IN": "কোন গ্রাহক টাকা জমা দিয়েছেন?",
                        "hi-IN": "किस ग्राहक ने पैसे जमा किए?",
                        "en-IN": "Which customer made this payment?",
                    }[lang],
                }
            res = bt.resolve_customer(db, shop.id, cname, args.get("customer_name_en"))
            if res["status"] == "exact":
                cust = res["customer"]
            elif res["status"] == "similar":
                cust = res["candidates"][0]
                reasons.append(
                    {
                        "bn-IN": f"আপনি কি {cust.name}-এর কথা বলছেন?",
                        "hi-IN": f"क्या आप {cust.name} की बात कर रहे हैं?",
                        "en-IN": f"Did you mean {cust.name}?",
                    }[lang]
                )
            else:
                return {
                    "kind": "clarify",
                    "question": {
                        "bn-IN": f"{cname} নামে কোনো গ্রাহকের খাতা পাওয়া যায়নি।",
                        "hi-IN": f"{cname} नाम का कोई ग्राहक नहीं मिला।",
                        "en-IN": f"No customer named {cname} was found.",
                    }[lang],
                }
            owed = bt.customer_outstanding_paise(db, shop.id, cust.id)
            if amt > max(owed, 0):
                reasons.append(
                    {
                        "bn-IN": f"জমা অঙ্ক ওনার বাকির (₹{fmt_rupees_human(max(owed, 0))}) চেয়ে বেশি।",
                        "hi-IN": f"जमा रकम बाकी (₹{fmt_rupees_human(max(owed, 0))}) से ज़्यादा है।",
                        "en-IN": f"Payment exceeds current outstanding (₹{fmt_rupees_human(max(owed, 0))}).",
                    }[lang]
                )
            if amt > large_paise:
                reasons.append({"bn-IN": "অঙ্কটা বেশ বড়।", "hi-IN": "रकम बड़ी है।", "en-IN": "Large amount."}[lang])
            plan = {
                "customer_id": cust.id,
                "amount": paise_to_str(amt),
                "method": args.get("method") or "cash",
                "note": args.get("note"),
            }
            fp = _fingerprint(shop.id, intent, plan)
            plan["fingerprint"] = fp
            if _recent_duplicate(db, shop.id, fp, settings.duplicate_window_s):
                reasons.append({"bn-IN": "এটা একটু আগেই লেখা হয়েছে।", "hi-IN": "यह अभी दर्ज हुआ था।", "en-IN": "Looks like a duplicate."}[lang])
            summary = {
                "bn-IN": f"{cust.name} ₹{fmt_rupees_human(amt)} জমা দিচ্ছেন।",
                "hi-IN": f"{cust.name} ₹{fmt_rupees_human(amt)} जमा कर रहे हैं।",
                "en-IN": f"Payment of ₹{fmt_rupees_human(amt)} from {cust.name}.",
            }[lang]
            if shop.voice_confirm_mode == "always" and not reasons:
                reasons.append({"bn-IN": "নিশ্চিত করুন।", "hi-IN": "पुष्टि करें।", "en-IN": "Please confirm."}[lang])
            return {"kind": "execute", "intent": intent, "plan": plan, "confirm_reasons": reasons, "summary": summary}

        if intent == "add_customer":
            name = (args.get("name") or "").strip()
            if not name:
                return {
                    "kind": "clarify",
                    "question": {"bn-IN": "গ্রাহকের নাম কী?", "hi-IN": "ग्राहक का नाम क्या है?", "en-IN": "What is the customer's name?"}[lang],
                }
            plan = {"name": name, "alias": args.get("name_en"), "phone": args.get("phone"), "notes": args.get("notes")}
            return {"kind": "execute", "intent": intent, "plan": plan, "confirm_reasons": reasons, "summary": name}

        if intent == "update_inventory":
            pname = (args.get("product_name") or "").strip()
            if not pname:
                return {
                    "kind": "clarify",
                    "question": {"bn-IN": "কোন জিনিসের স্টক আপডেট করব?", "hi-IN": "किस सामान का स्टॉक अपडेट करूँ?", "en-IN": "Which product should I update?"}[lang],
                }
            qty = args.get("quantity")
            if qty is None:
                return {
                    "kind": "clarify",
                    "question": {"bn-IN": f"{pname}-এর পরিমাণ কত?", "hi-IN": f"{pname} की मात्रा कितनी है?", "en-IN": f"What quantity for {pname}?"}[lang],
                }
            to_milli(qty, allow_zero=(args.get("action") == "set"), allow_negative=(args.get("action") == "adjustment"))
            plan = {
                "product_name": pname,
                "product_name_en": args.get("product_name_en"),
                "action": args.get("action") or "restock",
                "quantity": str(qty),
                "unit": args.get("unit") or "pcs",
                "purchase_price": args.get("purchase_price"),
                "selling_price": args.get("selling_price"),
                "low_stock_threshold": args.get("low_stock_threshold"),
                "note": args.get("note"),
            }
            summary = f"{pname}: {plan['action']} {plan['quantity']} {plan['unit']}"
            return {"kind": "execute", "intent": intent, "plan": plan, "confirm_reasons": reasons, "summary": summary}

        if intent == "record_expense":
            amt = to_paise(args.get("amount"), allow_zero=False)
            cat = (args.get("category") or "other").strip().lower()
            if amt > large_paise:
                reasons.append({"bn-IN": "অঙ্কটা বেশ বড়।", "hi-IN": "रकम बड़ी है।", "en-IN": "Large amount."}[lang])
            plan = {
                "category": cat,
                "amount": paise_to_str(amt),
                "expense_date": args.get("expense_date"),
                "description": args.get("description"),
            }
            fp = _fingerprint(shop.id, intent, plan)
            plan["fingerprint"] = fp
            if _recent_duplicate(db, shop.id, fp, settings.duplicate_window_s):
                reasons.append({"bn-IN": "এটা একটু আগেই লেখা হয়েছে।", "hi-IN": "यह अभी दर्ज हुआ था।", "en-IN": "Looks like a duplicate."}[lang])
            summary = {
                "bn-IN": f"খরচ ({cat}): ₹{fmt_rupees_human(amt)}।",
                "hi-IN": f"खर्च ({cat}): ₹{fmt_rupees_human(amt)}।",
                "en-IN": f"Expense ({cat}): ₹{fmt_rupees_human(amt)}.",
            }[lang]
            if shop.voice_confirm_mode == "always" and not reasons:
                reasons.append({"bn-IN": "নিশ্চিত করুন।", "hi-IN": "पुष्टि करें।", "en-IN": "Please confirm."}[lang])
            return {"kind": "execute", "intent": intent, "plan": plan, "confirm_reasons": reasons, "summary": summary}

    except MoneyError:
        return {
            "kind": "clarify",
            "question": {
                "bn-IN": "টাকার অঙ্ক বা পরিমাণ বুঝতে পারিনি। আবার বলুন।",
                "hi-IN": "रकम या मात्रा समझ नहीं आई। फिर से बोलिए।",
                "en-IN": "I could not understand the amount or quantity. Please say it again.",
            }[lang],
        }

    return {"kind": "clarify", "question": "Could you please repeat that?"}


# ===========================================================================
# EXECUTION OF VALIDATED PLANS AGAINST REAL DATABASE
# ===========================================================================
def _execute_plan(
    db: Session, shop: Shop, intent: str, plan: dict, lang: str, client_request_id: str
) -> tuple[str, dict, str]:
    """Execute a validated plan. Returns (status, result_dict, reply_text)."""
    if intent == "add_sale":
        sale, _ = bt.create_sale(
            db,
            shop.id,
            items_in=plan["items_in"],
            customer_id=plan.get("customer_id"),
            customer_name=plan.get("customer_name"),
            customer_alias=plan.get("customer_alias"),
            amount_paid=plan.get("amount_paid"),
            payment_method=plan.get("payment_method", "cash"),
            note=plan.get("note"),
            source="voice",
            idempotency_key=f"voice:{client_request_id}",
            fingerprint=plan.get("fingerprint"),
        )
        return "completed", {"sale": sale, "outstanding": sale.get("customer_outstanding_after")}, replies.reply_sale(sale, lang)

    if intent == "record_payment":
        pay, _ = bt.record_payment(
            db,
            shop.id,
            customer_id=plan["customer_id"],
            amount=plan["amount"],
            method=plan.get("method", "cash"),
            note=plan.get("note"),
            idempotency_key=f"voice:{client_request_id}",
            fingerprint=plan.get("fingerprint"),
        )
        return "completed", {"payment": pay, "outstanding": pay.get("customer_outstanding_after")}, replies.reply_payment(pay, lang)

    if intent == "add_customer":
        cust = bt.create_customer(
            db, shop.id, name=plan["name"], phone=plan.get("phone"), notes=plan.get("notes"), alias=plan.get("alias")
        )
        return "completed", {"customer": cust}, replies.reply_customer_created(cust, lang)

    if intent == "get_customer_balance":
        cname = (plan.get("customer_name") or "").strip()
        if cname:
            res = bt.resolve_customer(db, shop.id, cname, plan.get("customer_name_en"))
            if res["status"] == "exact":
                c = res["customer"]
            elif res["status"] == "similar":
                c = res["candidates"][0]
            else:
                q = {
                    "bn-IN": f"{cname} নামে কোনো গ্রাহকের খাতা নেই।",
                    "hi-IN": f"{cname} नाम का कोई खाता नहीं है।",
                    "en-IN": f"There is no customer named {cname}.",
                }[lang]
                return "answered", {"customer": None, "outstanding": "0.00"}, q
            bal = bt.customer_outstanding_paise(db, shop.id, c.id)
            data = {"customer": bt.serialize_customer(c, bal, None), "outstanding": paise_to_str(bal)}
            return "answered", data, replies.reply_customer_balance(data, lang)
        rep = bt.outstanding_report(db, shop.id)
        return "answered", rep, replies.reply_customer_balance(rep, lang)

    if intent == "update_inventory":
        prod = bt.resolve_product(db, shop.id, plan["product_name"], plan.get("product_name_en"))
        if prod and plan.get("action") != "create":
            updated = bt.update_stock(
                db, shop.id, prod.id,
                change_type=plan["action"] if plan["action"] in ("restock", "adjustment", "set") else "restock",
                quantity=plan["quantity"],
                note=plan.get("note") or "Updated via voice",
            )
            return "completed", {"product": updated}, replies.reply_inventory_updated(updated, lang)
        created = bt.create_product(
            db, shop.id,
            name=plan["product_name"],
            unit=plan.get("unit") or "pcs",
            purchase_price=plan.get("purchase_price"),
            selling_price=plan.get("selling_price"),
            stock_qty=plan["quantity"],
            low_stock_threshold=plan.get("low_stock_threshold") or "5",
            alias=plan.get("product_name_en"),
        )
        return "completed", {"product": created}, replies.reply_inventory_updated(created, lang)

    if intent == "check_inventory":
        pname = (plan.get("product_name") or "").strip()
        if pname:
            prod = bt.resolve_product(db, shop.id, pname, plan.get("product_name_en"))
            if not prod:
                q = {
                    "bn-IN": f"{pname} আপনার স্টক তালিকায় নেই।",
                    "hi-IN": f"{pname} आपके स्टॉक में नहीं मिला।",
                    "en-IN": f"{pname} is not in your inventory list.",
                }[lang]
                return "answered", {"product": None}, q
            data = {"product": bt.serialize_product(prod)}
            return "answered", data, replies.reply_inventory_check(data, lang)
        low = bt.get_low_stock_products(db, shop.id)
        return "answered", {"low_stock": low}, replies.reply_inventory_check({"low_stock": low}, lang)

    if intent == "record_expense":
        exp, _ = bt.create_expense(
            db, shop.id,
            category=plan["category"],
            amount=plan["amount"],
            expense_date=plan.get("expense_date"),
            description=plan.get("description"),
            source="voice",
            idempotency_key=f"voice:{client_request_id}",
            fingerprint=plan.get("fingerprint"),
        )
        return "completed", {"expense": exp}, replies.reply_expense(exp, lang)

    if intent == "get_daily_report":
        rep = bt.daily_report(db, shop.id, plan.get("date"))
        return "answered", {"report": rep}, replies.reply_daily_report(rep, lang)

    if intent == "get_monthly_report":
        rep = bt.monthly_report(db, shop.id, plan.get("month"))
        return "answered", {"report": rep}, replies.reply_monthly_report(rep, lang)

    if intent == "get_product_performance":
        items = bt.product_performance(db, shop.id, limit=int(plan.get("limit") or 5))
        return "answered", {"products": items}, replies.reply_product_perf(items, lang)

    raise bt.BusinessError(f"Unsupported intent: {intent}", 400)


# ===========================================================================
# PUBLIC ENTRY POINTS
# ===========================================================================
async def process_turn(
    db: Session,
    sarvam: SarvamClient,
    *,
    shop: Shop,
    user: User,
    client_request_id: str,
    conversation_id: int | None = None,
    language: str = "auto",
    speak: bool = True,
    text: str | None = None,
    audio_bytes: bytes | None = None,
    audio_filename: str = "recording.webm",
    audio_content_type: str = "audio/webm",
) -> dict:
    """Process one voice or text turn end-to-end."""
    settings = get_settings()
    fallback_lang = replies.pick_lang(language if language != "auto" else shop.preferred_language)
    timings = {"stt_ms": None, "llm_ms": None, "tts_ms": None}

    # 1. Idempotency check: if this client_request_id was already processed, return stored result
    prev_user_msg = db.scalar(
        select(ConversationMessage).where(
            ConversationMessage.shop_id == shop.id,
            ConversationMessage.client_request_id == client_request_id,
        )
    )
    if prev_user_msg:
        prev_asst = db.scalar(
            select(ConversationMessage)
            .where(
                ConversationMessage.conversation_id == prev_user_msg.conversation_id,
                ConversationMessage.role == "assistant",
                ConversationMessage.id > prev_user_msg.id,
            )
            .order_by(ConversationMessage.id.asc())
        )
        if prev_asst and prev_asst.result:
            cached_resp = dict(prev_asst.result)
            cached_resp.setdefault("audio_base64", None)
            cached_resp.setdefault("audio_mime", "audio/wav")
            return cached_resp

    conv = _get_or_create_conversation(db, shop, user, conversation_id, fallback_lang)

    async def _finish(
        *,
        status: str,
        transcript: str | None,
        lang: str,
        intent: str | None,
        intent_args: dict | None,
        reply_text: str,
        result: dict | None,
        pending_action: dict | None,
        error: dict | None,
        input_type: str,
        record_idempotency: bool = True,
    ) -> dict:
        audio_b64, tts_ms, tts_err = (None, None, None)
        if speak and reply_text and not (error and error["kind"] in ("not_configured", "auth", "credits")):
            audio_b64, tts_ms, tts_err = await synthesize_with_cache(db, sarvam, reply_text, lang)
            timings["tts_ms"] = tts_ms

        user_msg = ConversationMessage(
            conversation_id=conv.id,
            shop_id=shop.id,
            role="user",
            text=transcript or "",
            language=lang,
            input_type=input_type,
            client_request_id=client_request_id if record_idempotency else None,
        )
        db.add(user_msg)
        db.flush()

        resp_payload = {
            "conversation_id": conv.id,
            "message_id": 0,
            "status": status,
            "transcript": transcript,
            "language": lang,
            "intent": intent,
            "intent_args": intent_args,
            "reply_text": reply_text,
            "audio_base64": None,
            "audio_mime": "audio/wav",
            "tts_error": tts_err,
            "result": result,
            "pending_action": (
                {
                    "intent": pending_action["intent"],
                    "summary": pending_action["summary"],
                    "reasons": pending_action["reasons"],
                    "expires_at": pending_action["expires_at"],
                }
                if pending_action
                else None
            ),
            "error": error,
            "timings": timings,
        }
        asst_msg = ConversationMessage(
            conversation_id=conv.id,
            shop_id=shop.id,
            role="assistant",
            text=reply_text,
            language=lang,
            intent=intent,
            intent_args=intent_args,
            result=resp_payload,
            status=status,
        )
        db.add(asst_msg)
        conv.language = lang
        db.commit()
        resp_payload["message_id"] = asst_msg.id
        asst_msg.result = resp_payload
        db.commit()
        return {**resp_payload, "audio_base64": audio_b64}

    # 2. Acquire transcript (audio -> Saaras STT, or direct text fallback)
    input_type = "audio" if audio_bytes is not None else "text"
    transcript = (text or "").strip()
    detected_lang = fallback_lang

    if audio_bytes is not None:
        if len(audio_bytes) == 0 or len(audio_bytes) > settings.max_audio_bytes:
            return await _finish(
                status="error", transcript=None, lang=fallback_lang, intent=None, intent_args=None,
                reply_text=replies.reply_error("bad_audio", fallback_lang), result=None,
                pending_action=_check_pending_active(conv),
                error={"kind": "bad_audio", "message": "Audio file is empty or exceeds 5 MB limit"},
                input_type="audio", record_idempotency=False,
            )
        ext = "." + audio_filename.rsplit(".", 1)[-1].lower() if "." in audio_filename else ""
        base_ct = (audio_content_type or "").split(";")[0].strip().lower()
        if ext and ext not in ALLOWED_AUDIO_EXT and base_ct not in ALLOWED_AUDIO_CT:
            return await _finish(
                status="error", transcript=None, lang=fallback_lang, intent=None, intent_args=None,
                reply_text=replies.reply_error("bad_audio", fallback_lang), result=None,
                pending_action=_check_pending_active(conv),
                error={"kind": "bad_audio", "message": f"Unsupported audio format ({audio_content_type})"},
                input_type="audio", record_idempotency=False,
            )
        # Keyterms from shop's customers & products improve Saaras accuracy
        keyterms = [c.name for c in db.scalars(select(Customer).where(Customer.shop_id == shop.id).limit(25)).all()]
        keyterms += [p.name for p in db.scalars(select(Product).where(Product.shop_id == shop.id).limit(25)).all()]
        try:
            stt = await sarvam.transcribe(
                audio_bytes,
                filename=audio_filename,
                content_type=base_ct or "audio/webm",
                language_code="unknown" if language == "auto" else fallback_lang,
                keyterms=keyterms or None,
            )
        except SarvamError as e:
            return await _finish(
                status="error", transcript=None, lang=fallback_lang, intent=None, intent_args=None,
                reply_text=replies.reply_error(e.kind, fallback_lang), result=None,
                pending_action=_check_pending_active(conv),
                error={"kind": e.kind, "message": str(e)},
                input_type="audio", record_idempotency=False,
            )
        timings["stt_ms"] = stt.ms
        transcript = stt.transcript
        if stt.language_code in replies.LANGS:
            detected_lang = stt.language_code
        elif transcript:
            detected_lang = _detect_script_lang(transcript, fallback_lang)
    else:
        if transcript and language == "auto":
            detected_lang = _detect_script_lang(transcript, fallback_lang)

    if not transcript:
        return await _finish(
            status="error", transcript="", lang=detected_lang, intent=None, intent_args=None,
            reply_text=replies.reply_error("empty_transcript", detected_lang), result=None,
            pending_action=_check_pending_active(conv),
            error={"kind": "empty_transcript", "message": "No speech or text detected"},
            input_type=input_type, record_idempotency=False,
        )

    # 3. Fast-path yes/no for an active pending confirmation (zero LLM tokens!)
    active_pending = _check_pending_active(conv)
    if active_pending:
        yn = _match_yes_no(transcript)
        if yn == "cancel":
            conv.pending_action = None
            db.commit()
            return await _finish(
                status="cancelled", transcript=transcript, lang=detected_lang, intent="cancel", intent_args=None,
                reply_text=replies.reply_cancelled(detected_lang), result=None, pending_action=None, error=None,
                input_type=input_type,
            )
        if yn == "confirm":
            conv.pending_action = None
            db.commit()
            try:
                st, res, rtext = _execute_plan(
                    db, shop, active_pending["intent"], active_pending["plan"], detected_lang, client_request_id
                )
            except bt.BusinessError as e:
                return await _finish(
                    status="error", transcript=transcript, lang=detected_lang, intent=active_pending["intent"],
                    intent_args=None, reply_text=e.message, result=None, pending_action=None,
                    error={"kind": "bad_request", "message": e.message}, input_type=input_type,
                )
            return await _finish(
                status=st, transcript=transcript, lang=detected_lang, intent=active_pending["intent"],
                intent_args=active_pending["plan"], reply_text=rtext, result=res, pending_action=None, error=None,
                input_type=input_type,
            )

    # 4. Intent extraction via Sarvam reasoning model (sarvam-105b)
    known_customers = [c.name for c in db.scalars(select(Customer).where(Customer.shop_id == shop.id).limit(30)).all()]
    known_products = [p.name for p in db.scalars(select(Product).where(Product.shop_id == shop.id).limit(30)).all()]
    recent_msgs = [
        {"role": m.role, "text": m.text}
        for m in db.scalars(
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == conv.id)
            .order_by(ConversationMessage.id.desc())
            .limit(6)
        ).all()
    ]
    recent_msgs.reverse()

    try:
        llm = await intent_parser.parse_intent(
            sarvam,
            transcript=transcript,
            language=detected_lang,
            shop_name=shop.name,
            known_customers=known_customers,
            known_products=known_products,
            history=recent_msgs,
            session_id=f"shop-{shop.id}-conv-{conv.id}",
        )
    except SarvamError as e:
        return await _finish(
            status="error", transcript=transcript, lang=detected_lang, intent=None, intent_args=None,
            reply_text=replies.reply_error(e.kind, detected_lang), result=None,
            pending_action=active_pending, error={"kind": e.kind, "message": str(e)},
            input_type=input_type, record_idempotency=False,
        )
    timings["llm_ms"] = llm.ms

    if not llm.tool_call:
        q = llm.content or replies.reply_error("bad_response", detected_lang)
        return await _finish(
            status="clarification", transcript=transcript, lang=detected_lang, intent="unknown_intent",
            intent_args=None, reply_text=q, result=None, pending_action=None, error=None, input_type=input_type,
        )

    intent = llm.tool_call.name
    raw_args = llm.tool_call.arguments

    # 5. Deterministic validation & confirmation gate
    planned = _plan_intent(db, shop, intent, raw_args, detected_lang)
    if planned["kind"] == "clarify":
        conv.pending_action = None
        db.commit()
        return await _finish(
            status="clarification", transcript=transcript, lang=detected_lang, intent=intent,
            intent_args=raw_args, reply_text=planned["question"], result=None, pending_action=None, error=None,
            input_type=input_type,
        )

    if planned["confirm_reasons"]:
        exp = iso(utcnow() + timedelta(seconds=settings.pending_action_ttl_s))
        pending_obj = {
            "intent": planned["intent"],
            "plan": planned["plan"],
            "summary": planned["summary"],
            "reasons": planned["confirm_reasons"],
            "expires_at": exp,
        }
        conv.pending_action = pending_obj
        db.commit()
        prompt = replies.reply_confirm_prompt(planned["summary"], planned["confirm_reasons"], detected_lang)
        return await _finish(
            status="needs_confirmation", transcript=transcript, lang=detected_lang, intent=planned["intent"],
            intent_args=raw_args, reply_text=prompt, result=None, pending_action=pending_obj, error=None,
            input_type=input_type,
        )

    # 6. Execute business tool against SQLite/Postgres
    conv.pending_action = None
    db.commit()
    try:
        st, res, rtext = _execute_plan(db, shop, planned["intent"], planned["plan"], detected_lang, client_request_id)
    except bt.BusinessError as e:
        return await _finish(
            status="error", transcript=transcript, lang=detected_lang, intent=planned["intent"],
            intent_args=raw_args, reply_text=e.message, result=None, pending_action=None,
            error={"kind": "bad_request", "message": e.message}, input_type=input_type,
        )
    return await _finish(
        status=st, transcript=transcript, lang=detected_lang, intent=planned["intent"],
        intent_args=raw_args, reply_text=rtext, result=res, pending_action=None, error=None,
        input_type=input_type,
    )


async def confirm_pending(
    db: Session,
    sarvam: SarvamClient,
    *,
    shop: Shop,
    user: User,
    conversation_id: int,
    decision: str,
    client_request_id: str,
    speak: bool = True,
) -> dict:
    conv = db.scalar(select(Conversation).where(Conversation.id == conversation_id, Conversation.shop_id == shop.id))
    if not conv:
        raise bt.BusinessError("Conversation not found", 404)
    lang = replies.pick_lang(conv.language or shop.preferred_language)
    pending = _check_pending_active(conv)
    if not pending:
        raise bt.BusinessError("No active pending action to confirm", 400)
    # Delegate through process_turn with canonical confirm/cancel text so idempotency & TTS work identically
    word = "yes" if decision == "confirm" else "no"
    return await process_turn(
        db, sarvam, shop=shop, user=user, client_request_id=client_request_id,
        conversation_id=conv.id, language=lang, speak=speak, text=word,
    )
