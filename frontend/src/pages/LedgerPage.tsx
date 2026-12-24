import React, { useEffect, useState } from "react";
import {
  Bell,
  BookOpen,
  Check,
  ExternalLink,
  IndianRupee,
  Plus,
  Search,
  UserPlus,
} from "lucide-react";
import { api } from "../lib/api";
import { formatDateTime, formatINR } from "../lib/format";
import { Badge, Button, Card, EmptyState, Modal, PageHeader, inputCls, labelCls } from "../components/UI";
import type { Customer, CustomerDetail, Lang, Reminder } from "../types";

export default function LedgerPage() {
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [q, setQ] = useState("");
  const [onlyDue, setOnlyDue] = useState(false);
  const [selected, setSelected] = useState<CustomerDetail | null>(null);
  const [loading, setLoading] = useState(true);

  // Add customer modal
  const [addOpen, setAddOpen] = useState(false);
  const [cName, setCName] = useState("");
  const [cPhone, setCPhone] = useState("");
  const [cLang, setCLang] = useState<Lang>("bn-IN");
  const [cNotes, setCNotes] = useState("");
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  // Payment modal
  const [payOpen, setPayOpen] = useState(false);
  const [payIdem, setPayIdem] = useState(() => crypto.randomUUID());
  const [payAmt, setPayAmt] = useState("");
  const [payMethod, setPayMethod] = useState<"cash" | "upi" | "card" | "other">("cash");
  const [payNote, setPayNote] = useState("");

  // Reminder modal
  const [remOpen, setRemOpen] = useState(false);
  const [remLang, setRemLang] = useState<Lang>("bn-IN");
  const [reminder, setReminder] = useState<Reminder | null>(null);
  const [remText, setRemText] = useState("");

  const load = () => {
    setLoading(true);
    api
      .listCustomers(q, onlyDue)
      .then(setCustomers)
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, [q, onlyDue]);

  const openCustomer = async (id: number) => {
    const det = await api.getCustomer(id);
    setSelected(det);
  };

  const totalOutstandingPaise = customers.reduce((s, c) => {
    const [r, p = "00"] = c.outstanding.split(".");
    const sign = r.startsWith("-") ? -1 : 1;
    const val = Math.abs(parseInt(r, 10)) * 100 + parseInt(p.padEnd(2, "0").slice(0, 2), 10);
    return s + Math.max(0, sign * val);
  }, 0);

  const submitCustomer = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setSaving(true);
    try {
      const c = await api.createCustomer({
        name: cName,
        phone: cPhone || undefined,
        preferred_language: cLang,
        notes: cNotes || undefined,
      });
      setAddOpen(false);
      setCName("");
      setCPhone("");
      setCNotes("");
      load();
      openCustomer(c.id);
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "Failed to add customer");
    } finally {
      setSaving(false);
    }
  };

  const submitPayment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setErr(null);
    setSaving(true);
    try {
      await api.recordPayment({ customer_id: selected.id, amount: payAmt, method: payMethod, note: payNote || undefined }, payIdem);
      setPayOpen(false);
      setPayAmt("");
      setPayNote("");
      load();
      openCustomer(selected.id);
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "Failed to record payment");
    } finally {
      setSaving(false);
    }
  };

  const startReminder = async (lang: Lang) => {
    if (!selected) return;
    setErr(null);
    setSaving(true);
    try {
      const r = await api.draftReminder(selected.id, lang);
      setReminder(r);
      setRemText(r.message);
      setRemLang(lang);
      setRemOpen(true);
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "Could not draft reminder");
    } finally {
      setSaving(false);
    }
  };

  const approveReminder = async () => {
    if (!reminder) return;
    setSaving(true);
    try {
      if (remText !== reminder.message && reminder.status === "draft") {
        await api.updateReminder(reminder.id, remText);
      }
      const approved = await api.approveReminder(reminder.id);
      setReminder(approved);
    } finally {
      setSaving(false);
    }
  };

  const markReminderSent = async () => {
    if (!reminder) return;
    setSaving(true);
    try {
      const updated = await api.markReminderSent(reminder.id);
      setReminder(updated);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Udhaar Ledger · খাতা / बही-खाता"
        subtitle="Track customer credit balances, record partial/full repayments, and prepare approved payment reminders."
        right={
          <Button
            onClick={() => {
              setErr(null);
              setAddOpen(true);
            }}
          >
            <UserPlus className="w-4 h-4" /> Add Customer
          </Button>
        }
      />

      {/* Summary & Search */}
      <div className="grid sm:grid-cols-3 gap-4">
        <Card className="p-4 bg-gradient-to-br from-[#0B132B] to-[#1E293B] text-white border-0 border-t-4 border-t-orange-500 shadow-lg">
          <p className="text-xs text-amber-200/90 font-medium">Total Outstanding Udhaar · মোট বাকি</p>
          <p className="text-2xl font-extrabold text-amber-300 mt-1">
            {formatINR((totalOutstandingPaise / 100).toFixed(2))}
          </p>
        </Card>
        <Card className="p-4 sm:col-span-2 flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
            <input
              className={`${inputCls} pl-10`}
              placeholder="Search customers by name or phone…"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>
          <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer shrink-0">
            <input
              type="checkbox"
              checked={onlyDue}
              onChange={(e) => setOnlyDue(e.target.checked)}
              className="rounded accent-emerald-600"
            />
            Only with dues
          </label>
        </Card>
      </div>

      {err && <div className="rounded-xl bg-rose-50 border border-rose-200 p-3 text-xs text-rose-700">{err}</div>}

      <div className="grid lg:grid-cols-5 gap-5">
        {/* Customer List */}
        <Card className="lg:col-span-2 overflow-hidden">
          {loading ? (
            <p className="p-6 text-center text-xs text-slate-400">Loading customers…</p>
          ) : customers.length === 0 ? (
            <EmptyState
              icon={<BookOpen className="w-5 h-5" />}
              title="No customers found"
              subtitle="Add a customer or mention their name in a voice sale."
              action={
                <Button size="sm" onClick={() => setAddOpen(true)}>
                  <Plus className="w-4 h-4" /> Add Customer
                </Button>
              }
            />
          ) : (
            <div className="divide-y divide-slate-100 max-h-[540px] overflow-y-auto">
              {customers.map((c) => {
                const due = Number(c.outstanding) > 0;
                const active = selected?.id === c.id;
                return (
                  <button
                    key={c.id}
                    onClick={() => openCustomer(c.id)}
                    className={`w-full text-left px-4 py-3.5 flex items-center justify-between gap-2 transition cursor-pointer ${
                      active ? "bg-emerald-50/80" : "hover:bg-slate-50"
                    }`}
                  >
                    <div className="min-w-0">
                      <p className="text-sm font-semibold text-slate-900 truncate">{c.name}</p>
                      <p className="text-xs text-slate-400">{c.phone || "No phone"}</p>
                    </div>
                    <Badge tone={due ? "amber" : "emerald"}>{formatINR(c.outstanding)}</Badge>
                  </button>
                );
              })}
            </div>
          )}
        </Card>

        {/* Customer Detail & Ledger History */}
        <Card className="lg:col-span-3 p-5">
          {!selected ? (
            <EmptyState
              icon={<BookOpen className="w-6 h-6" />}
              title="Select a customer"
              subtitle="Click any customer on the left to view their purchase/payment history, record a payment, or draft a payment reminder."
            />
          ) : (
            <div className="space-y-5">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
                <div>
                  <h2 className="text-lg font-bold text-slate-900">{selected.name}</h2>
                  <p className="text-xs text-slate-500">
                    {selected.phone || "No phone"} · Total bought: {formatINR(selected.total_purchases)} · Paid:{" "}
                    {formatINR(selected.total_paid)}
                  </p>
                </div>
                <div className="text-right">
                  <p className="text-[11px] text-slate-500">Outstanding</p>
                  <p className="text-xl font-bold text-amber-700">{formatINR(selected.outstanding)}</p>
                </div>
              </div>

              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  onClick={() => {
                    setPayIdem(crypto.randomUUID());
                    setPayAmt(Number(selected.outstanding) > 0 ? selected.outstanding : "");
                    setErr(null);
                    setPayOpen(true);
                  }}
                >
                  <IndianRupee className="w-4 h-4" /> Record Payment
                </Button>
                {Number(selected.outstanding) > 0 && (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => startReminder(selected.preferred_language || "bn-IN")}
                    loading={saving}
                  >
                    <Bell className="w-4 h-4 text-emerald-600" /> Prepare Payment Reminder
                  </Button>
                )}
              </div>

              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-2">Ledger History</h3>
                {selected.history.length === 0 ? (
                  <p className="text-xs text-slate-400 py-6 text-center">No sales or payments yet for {selected.name}.</p>
                ) : (
                  <div className="divide-y divide-slate-100">
                    {selected.history.map((h) => (
                      <div key={`${h.type}-${h.id}`} className="py-2.5 flex items-center justify-between text-sm">
                        <div>
                          <p className="font-medium text-slate-900">
                            {h.type === "sale" ? `Sale ${h.invoice_no || ""}` : `Payment (${h.method || "cash"})`}
                          </p>
                          <p className="text-xs text-slate-400">
                            {formatDateTime(h.date)} {h.note ? `· ${h.note}` : ""}
                          </p>
                        </div>
                        <div className="text-right">
                          <p className={`font-semibold ${h.type === "sale" ? "text-amber-700" : "text-emerald-700"}`}>
                            {h.type === "sale" ? "+" : "-"}
                            {formatINR(h.amount)}
                          </p>
                          <p className="text-[11px] text-slate-400">Bal: {formatINR(h.running_balance)}</p>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </Card>
      </div>

      {/* Add Customer Modal */}
      <Modal open={addOpen} onClose={() => setAddOpen(false)} title="Add Customer">
        <form onSubmit={submitCustomer} className="space-y-4">
          <div>
            <label className={labelCls}>Customer Name *</label>
            <input className={inputCls} required placeholder="e.g. Rahul" value={cName} onChange={(e) => setCName(e.target.value)} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={labelCls}>Phone</label>
              <input className={inputCls} placeholder="98XXXXXXXX" value={cPhone} onChange={(e) => setCPhone(e.target.value)} />
            </div>
            <div>
              <label className={labelCls}>Reminder Language</label>
              <select className={inputCls} value={cLang} onChange={(e) => setCLang(e.target.value as Lang)}>
                <option value="bn-IN">বাংলা</option>
                <option value="hi-IN">हिन्दी</option>
                <option value="en-IN">English</option>
              </select>
            </div>
          </div>
          <div>
            <label className={labelCls}>Notes</label>
            <input className={inputCls} placeholder="Optional address or note" value={cNotes} onChange={(e) => setCNotes(e.target.value)} />
          </div>
          <Button type="submit" loading={saving} className="w-full">
            Save Customer
          </Button>
        </form>
      </Modal>

      {/* Record Payment Modal */}
      <Modal open={payOpen} onClose={() => setPayOpen(false)} title={`Record Payment — ${selected?.name || ""}`}>
        <form onSubmit={submitPayment} className="space-y-4">
          <div>
            <label className={labelCls}>Amount Received (₹) *</label>
            <input
              className={inputCls}
              type="number"
              step="0.01"
              min="0.01"
              required
              value={payAmt}
              onChange={(e) => setPayAmt(e.target.value)}
            />
          </div>
          <div>
            <label className={labelCls}>Payment Method</label>
            <select className={inputCls} value={payMethod} onChange={(e) => setPayMethod(e.target.value as typeof payMethod)}>
              <option value="cash">Cash</option>
              <option value="upi">UPI</option>
              <option value="card">Card</option>
              <option value="other">Other</option>
            </select>
          </div>
          <div>
            <label className={labelCls}>Note</label>
            <input className={inputCls} placeholder="Optional note" value={payNote} onChange={(e) => setPayNote(e.target.value)} />
          </div>
          <Button type="submit" loading={saving} className="w-full">
            Save Payment
          </Button>
        </form>
      </Modal>

      {/* Payment Reminder Preview & Approval Modal */}
      <Modal open={remOpen} onClose={() => setRemOpen(false)} title="Payment Reminder (Approval Required)">
        {reminder && (
          <div className="space-y-4">
            <div className="flex items-center justify-between gap-2">
              <div className="flex gap-1.5">
                {(["bn-IN", "hi-IN", "en-IN"] as Lang[]).map((l) => (
                  <button
                    key={l}
                    type="button"
                    disabled={reminder.status !== "draft"}
                    onClick={() => startReminder(l)}
                    className={`px-2.5 py-1 rounded-lg text-xs font-medium cursor-pointer disabled:opacity-50 ${
                      remLang === l ? "bg-emerald-600 text-white" : "bg-slate-100 text-slate-600"
                    }`}
                  >
                    {l === "bn-IN" ? "বাংলা" : l === "hi-IN" ? "हिन्दी" : "English"}
                  </button>
                ))}
              </div>
              <Badge tone={reminder.status === "draft" ? "amber" : "emerald"}>{reminder.status}</Badge>
            </div>

            <div>
              <label className={labelCls}>Message Preview (editable before approval)</label>
              <textarea
                rows={4}
                disabled={reminder.status !== "draft"}
                className={inputCls}
                value={remText}
                onChange={(e) => setRemText(e.target.value)}
              />
            </div>

            {reminder.status === "draft" ? (
              <div className="space-y-2">
                <p className="text-xs text-slate-500">
                  DukaanOS never sends messages automatically without a configured SMS/WhatsApp provider. Approve to
                  generate your WhatsApp / SMS launch link.
                </p>
                <Button onClick={approveReminder} loading={saving} className="w-full">
                  <Check className="w-4 h-4" /> Approve Reminder
                </Button>
              </div>
            ) : (
              <div className="space-y-3">
                <div className="rounded-xl bg-emerald-50 border border-emerald-200 p-3 text-xs text-emerald-900">
                  Approved — open WhatsApp or SMS below to send this message from your own device.
                </div>
                <div className="grid grid-cols-2 gap-2">
                  {reminder.whatsapp_url && (
                    <a
                      href={reminder.whatsapp_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-600 text-white text-sm font-medium py-2.5 hover:bg-emerald-700"
                    >
                      Open WhatsApp <ExternalLink className="w-3.5 h-3.5" />
                    </a>
                  )}
                  {reminder.sms_url && (
                    <a
                      href={reminder.sms_url}
                      className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-slate-900 text-white text-sm font-medium py-2.5 hover:bg-slate-800"
                    >
                      Open SMS <ExternalLink className="w-3.5 h-3.5" />
                    </a>
                  )}
                </div>
                {reminder.status === "approved" && (
                  <Button variant="ghost" size="sm" onClick={markReminderSent} loading={saving} className="w-full">
                    Mark as Sent Manually
                  </Button>
                )}
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}
