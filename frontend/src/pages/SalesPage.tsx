import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Plus, Printer, Receipt, Trash2, XCircle } from "lucide-react";
import { api } from "../lib/api";
import { formatDateTime, formatINR, paiseToMoneyStr, strToPaise } from "../lib/format";
import { Badge, Button, Card, EmptyState, Modal, PageHeader, inputCls, labelCls } from "../components/UI";
import type { Customer, Product, Sale } from "../types";

interface DraftItem {
  product_id: number | null;
  name: string;
  quantity: string;
  unit: string;
  unit_price: string;
}

export default function SalesPage() {
  const [sales, setSales] = useState<Sale[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);

  // New sale form state
  const [idemKey, setIdemKey] = useState(() => crypto.randomUUID());
  const [customerId, setCustomerId] = useState<string>("");
  const [customerName, setCustomerName] = useState("");
  const [items, setItems] = useState<DraftItem[]>([{ product_id: null, name: "", quantity: "1", unit: "pcs", unit_price: "" }]);
  const [discount, setDiscount] = useState("0");
  const [amountPaid, setAmountPaid] = useState("");
  const [paidEdited, setPaidEdited] = useState(false);
  const [method, setMethod] = useState<"cash" | "upi" | "card" | "other">("cash");
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formErr, setFormErr] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    Promise.all([api.listSales({ limit: 100 }), api.listCustomers(), api.listProducts()])
      .then(([s, c, p]) => {
        setSales(s.items);
        setCustomers(c);
        setProducts(p);
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  // Compute live total using integer paise (never floats)
  const subtotalPaise = items.reduce((sum, it) => {
    const qty = Number(it.quantity) || 0;
    const up = strToPaise(it.unit_price);
    return sum + Math.round(qty * up);
  }, 0);
  const discountPaise = strToPaise(discount);
  const totalPaise = Math.max(0, subtotalPaise - discountPaise);

  const paidPaise = paidEdited ? strToPaise(amountPaid) : totalPaise;
  const duePaise = Math.max(0, totalPaise - paidPaise);

  const openModal = () => {
    setIdemKey(crypto.randomUUID());
    setCustomerId("");
    setCustomerName("");
    setItems([{ product_id: null, name: "", quantity: "1", unit: "pcs", unit_price: "" }]);
    setDiscount("0");
    setAmountPaid("");
    setPaidEdited(false);
    setMethod("cash");
    setNote("");
    setFormErr(null);
    setModalOpen(true);
  };

  const handleProductPick = (idx: number, prodIdStr: string) => {
    const prod = products.find((p) => p.id === Number(prodIdStr));
    setItems((prev) =>
      prev.map((it, i) =>
        i === idx
          ? prod
            ? {
                ...it,
                product_id: prod.id,
                name: prod.name,
                unit: prod.unit,
                unit_price: prod.selling_price || "",
              }
            : { ...it, product_id: null }
          : it
      )
    );
  };

  const submitSale = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormErr(null);
    setSubmitting(true);
    try {
      await api.createSale(
        {
          customer_id: customerId ? Number(customerId) : null,
          customer_name: !customerId && customerName.trim() ? customerName.trim() : null,
          items: items.map((it) => ({
            product_id: it.product_id,
            name: it.name,
            quantity: it.quantity,
            unit: it.unit,
            unit_price: it.unit_price,
          })),
          discount: discount || "0",
          amount_paid: paidEdited ? amountPaid || "0" : paiseToMoneyStr(totalPaise),
          payment_method: method,
          note: note.trim() || undefined,
        },
        idemKey
      );
      setModalOpen(false);
      load();
    } catch (err) {
      setFormErr(err instanceof Error ? err.message : "Failed to save sale");
    } finally {
      setSubmitting(false);
    }
  };

  const handleVoid = async (id: number) => {
    if (!window.confirm("Void this sale? Stock will be restored and at-sale payment reversed.")) return;
    await api.voidSale(id);
    load();
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Sales & Billing"
        subtitle="Record cash, UPI, or credit (udhaar) sales with automatic inventory deduction and printable receipts."
        right={
          <Button onClick={openModal}>
            <Plus className="w-4 h-4" /> New Sale
          </Button>
        }
      />

      <Card className="overflow-hidden">
        {loading ? (
          <p className="p-8 text-center text-sm text-slate-400">Loading sales…</p>
        ) : sales.length === 0 ? (
          <EmptyState
            icon={<Receipt className="w-6 h-6" />}
            title="No sales recorded yet"
            subtitle="Record your first sale manually or via the Voice Assistant."
            action={<Button onClick={openModal}>Record First Sale</Button>}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 border-b border-slate-200 text-xs text-slate-500 uppercase">
                <tr>
                  <th className="px-4 py-3">Invoice</th>
                  <th className="px-4 py-3">Customer</th>
                  <th className="px-4 py-3 text-right">Total</th>
                  <th className="px-4 py-3 text-right">Paid</th>
                  <th className="px-4 py-3 text-right">Due</th>
                  <th className="px-4 py-3">Source / Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {sales.map((s) => (
                  <tr key={s.id} className={s.status === "void" ? "opacity-50 bg-slate-50/50" : "hover:bg-slate-50/70"}>
                    <td className="px-4 py-3">
                      <p className="font-semibold text-slate-900">{s.invoice_no}</p>
                      <p className="text-xs text-slate-400">{formatDateTime(s.created_at)}</p>
                    </td>
                    <td className="px-4 py-3">{s.customer_name || <span className="text-slate-400">Walk-in</span>}</td>
                    <td className="px-4 py-3 text-right font-semibold">{formatINR(s.total)}</td>
                    <td className="px-4 py-3 text-right text-emerald-700">{formatINR(s.amount_paid)}</td>
                    <td className="px-4 py-3 text-right font-medium text-amber-700">{formatINR(s.due)}</td>
                    <td className="px-4 py-3 space-x-1">
                      <Badge tone={s.source === "voice" ? "teal" : "slate"}>{s.source}</Badge>
                      {s.status === "void" && <Badge tone="rose">void</Badge>}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <Link
                          to={`/sales/${s.id}/receipt`}
                          className="p-1.5 rounded-lg text-slate-500 hover:text-emerald-700 hover:bg-emerald-50"
                          title="Print Receipt"
                        >
                          <Printer className="w-4 h-4" />
                        </Link>
                        {s.status === "completed" && (
                          <button
                            onClick={() => handleVoid(s.id)}
                            className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 cursor-pointer"
                            title="Void Sale"
                          >
                            <XCircle className="w-4 h-4" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Record New Sale">
        {formErr && <div className="mb-3 rounded-xl bg-rose-50 border border-rose-200 p-3 text-xs text-rose-700">{formErr}</div>}
        <form onSubmit={submitSale} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className={labelCls}>Existing Customer</label>
              <select
                className={inputCls}
                value={customerId}
                onChange={(e) => {
                  setCustomerId(e.target.value);
                  if (e.target.value) setCustomerName("");
                }}
              >
                <option value="">Walk-in / New Customer</option>
                {customers.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} (Due: {formatINR(c.outstanding)})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className={labelCls}>Or New Customer Name</label>
              <input
                className={inputCls}
                disabled={Boolean(customerId)}
                placeholder="e.g. Rahul"
                value={customerName}
                onChange={(e) => setCustomerName(e.target.value)}
              />
            </div>
          </div>

          <div className="space-y-2.5">
            <div className="flex items-center justify-between">
              <label className={labelCls}>Line Items</label>
              <button
                type="button"
                onClick={() =>
                  setItems((p) => [...p, { product_id: null, name: "", quantity: "1", unit: "pcs", unit_price: "" }])
                }
                className="text-xs font-semibold text-emerald-700 hover:underline cursor-pointer"
              >
                + Add item
              </button>
            </div>
            {items.map((it, idx) => (
              <div key={idx} className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
                <div className="grid grid-cols-2 gap-2">
                  <select
                    className={inputCls}
                    value={it.product_id ?? ""}
                    onChange={(e) => handleProductPick(idx, e.target.value)}
                  >
                    <option value="">Custom item…</option>
                    {products.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name} ({p.stock_qty} {p.unit})
                      </option>
                    ))}
                  </select>
                  <input
                    className={inputCls}
                    required
                    placeholder="Item name *"
                    value={it.name}
                    onChange={(e) =>
                      setItems((prev) => prev.map((x, i) => (i === idx ? { ...x, name: e.target.value } : x)))
                    }
                  />
                </div>
                <div className="grid grid-cols-3 gap-2 items-center">
                  <input
                    className={inputCls}
                    required
                    type="number"
                    step="0.001"
                    min="0.001"
                    placeholder="Qty"
                    value={it.quantity}
                    onChange={(e) =>
                      setItems((prev) => prev.map((x, i) => (i === idx ? { ...x, quantity: e.target.value } : x)))
                    }
                  />
                  <input
                    className={inputCls}
                    required
                    type="number"
                    step="0.01"
                    min="0"
                    placeholder="Unit ₹"
                    value={it.unit_price}
                    onChange={(e) =>
                      setItems((prev) => prev.map((x, i) => (i === idx ? { ...x, unit_price: e.target.value } : x)))
                    }
                  />
                  <div className="flex items-center justify-end gap-2">
                    <span className="text-xs font-semibold text-slate-700">
                      {formatINR(paiseToMoneyStr(Math.round((Number(it.quantity) || 0) * strToPaise(it.unit_price))))}
                    </span>
                    {items.length > 1 && (
                      <button
                        type="button"
                        onClick={() => setItems((prev) => prev.filter((_, i) => i !== idx))}
                        className="text-rose-500 hover:text-rose-700 cursor-pointer"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </div>

          <div className="rounded-xl bg-emerald-50/70 border border-emerald-200 p-3.5 grid grid-cols-3 gap-2 text-center">
            <div>
              <p className="text-[11px] text-slate-500">Total</p>
              <p className="text-base font-bold text-slate-900">{formatINR(paiseToMoneyStr(totalPaise))}</p>
            </div>
            <div>
              <p className="text-[11px] text-slate-500">Paid Now</p>
              <p className="text-base font-bold text-emerald-700">{formatINR(paiseToMoneyStr(paidPaise))}</p>
            </div>
            <div>
              <p className="text-[11px] text-slate-500">Remaining Due</p>
              <p className="text-base font-bold text-amber-700">{formatINR(paiseToMoneyStr(duePaise))}</p>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className={labelCls}>Discount (₹)</label>
              <input
                className={inputCls}
                type="number"
                step="0.01"
                min="0"
                value={discount}
                onChange={(e) => setDiscount(e.target.value)}
              />
            </div>
            <div>
              <label className={labelCls}>Amount Paid (₹)</label>
              <input
                className={inputCls}
                type="number"
                step="0.01"
                min="0"
                value={paidEdited ? amountPaid : paiseToMoneyStr(totalPaise)}
                onChange={(e) => {
                  setPaidEdited(true);
                  setAmountPaid(e.target.value);
                }}
              />
            </div>
            <div>
              <label className={labelCls}>Payment Method</label>
              <select className={inputCls} value={method} onChange={(e) => setMethod(e.target.value as typeof method)}>
                <option value="cash">Cash</option>
                <option value="upi">UPI</option>
                <option value="card">Card</option>
                <option value="other">Other</option>
              </select>
            </div>
          </div>

          <div>
            <label className={labelCls}>Note</label>
            <input className={inputCls} placeholder="Optional note" value={note} onChange={(e) => setNote(e.target.value)} />
          </div>

          <Button type="submit" loading={submitting} className="w-full" size="lg">
            Save Sale ({formatINR(paiseToMoneyStr(totalPaise))})
          </Button>
        </form>
      </Modal>
    </div>
  );
}
