import React, { useEffect, useState } from "react";
import { AlertTriangle, ArrowDownUp, Package, Pencil, Plus, Search } from "lucide-react";
import { api } from "../lib/api";
import { formatDateTime, formatINR } from "../lib/format";
import { Badge, Button, Card, EmptyState, Modal, PageHeader, inputCls, labelCls } from "../components/UI";
import type { InventoryMovement, LowStockProduct, Product } from "../types";

export default function InventoryPage() {
  const [products, setProducts] = useState<Product[]>([]);
  const [lowStock, setLowStock] = useState<LowStockProduct[]>([]);
  const [movements, setMovements] = useState<InventoryMovement[]>([]);
  const [q, setQ] = useState("");
  const [onlyLow, setOnlyLow] = useState(false);
  const [loading, setLoading] = useState(true);

  const [addOpen, setAddOpen] = useState(false);
  const [editingProd, setEditingProd] = useState<Product | null>(null);
  const [form, setForm] = useState({
    name: "",
    sku: "",
    unit: "pcs",
    purchase_price: "",
    selling_price: "",
    stock_qty: "0",
    low_stock_threshold: "5",
  });

  const [stockProd, setStockProd] = useState<Product | null>(null);
  const [stockType, setStockType] = useState<"restock" | "adjustment" | "set">("restock");
  const [stockQty, setStockQty] = useState("");
  const [stockNote, setStockNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    Promise.all([api.listProducts(q, onlyLow), api.lowStockProducts(), api.listMovements()])
      .then(([p, l, m]) => {
        setProducts(p);
        setLowStock(l);
        setMovements(m);
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, [q, onlyLow]);

  const openEdit = (p: Product) => {
    setEditingProd(p);
    setForm({
      name: p.name,
      sku: p.sku || "",
      unit: p.unit,
      purchase_price: p.purchase_price || "",
      selling_price: p.selling_price || "",
      stock_qty: p.stock_qty,
      low_stock_threshold: p.low_stock_threshold,
    });
    setErr(null);
    setAddOpen(true);
  };

  const submitProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setSaving(true);
    try {
      if (editingProd) {
        await api.updateProduct(editingProd.id, {
          name: form.name,
          sku: form.sku || null,
          unit: form.unit || "pcs",
          purchase_price: form.purchase_price || null,
          selling_price: form.selling_price || null,
          low_stock_threshold: form.low_stock_threshold || "5",
        });
      } else {
        await api.createProduct({
          name: form.name,
          sku: form.sku || undefined,
          unit: form.unit || "pcs",
          purchase_price: form.purchase_price || undefined,
          selling_price: form.selling_price || undefined,
          stock_qty: form.stock_qty || "0",
          low_stock_threshold: form.low_stock_threshold || "5",
        });
      }
      setAddOpen(false);
      setEditingProd(null);
      setForm({ name: "", sku: "", unit: "pcs", purchase_price: "", selling_price: "", stock_qty: "0", low_stock_threshold: "5" });
      load();
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "Failed to save product");
    } finally {
      setSaving(false);
    }
  };

  const submitStock = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!stockProd) return;
    setErr(null);
    setSaving(true);
    try {
      await api.updateStock(stockProd.id, { change_type: stockType, quantity: stockQty, note: stockNote || undefined });
      setStockProd(null);
      setStockQty("");
      setStockNote("");
      load();
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "Failed to update stock");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Inventory Management"
        subtitle="Manage products, track purchase & selling prices, and get automatic restock suggestions."
        right={
          <Button
            onClick={() => {
              setErr(null);
              setAddOpen(true);
            }}
          >
            <Plus className="w-4 h-4" /> Add Product
          </Button>
        }
      />

      {/* Restock Suggestions */}
      {lowStock.length > 0 && (
        <Card className="p-4 bg-amber-50/70 border-amber-200">
          <div className="flex items-center gap-2 text-amber-900 font-semibold text-sm mb-2">
            <AlertTriangle className="w-4 h-4 text-amber-600" />
            Restock Suggestions ({lowStock.length} low-stock item{lowStock.length > 1 ? "s" : ""})
          </div>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
            {lowStock.slice(0, 6).map((p) => (
              <div key={p.id} className="bg-white rounded-xl p-3 border border-amber-200/80 flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <p className="text-xs font-semibold text-slate-900 truncate">{p.name}</p>
                  <p className="text-[11px] text-slate-500">
                    Left: {p.stock_qty} {p.unit} · Suggest: +{p.suggested_restock_qty}
                  </p>
                </div>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => {
                    setStockProd(p);
                    setStockType("restock");
                    setStockQty(p.suggested_restock_qty);
                    setErr(null);
                  }}
                >
                  Restock
                </Button>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Search Bar */}
      <Card className="p-4 flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
          <input
            className={`${inputCls} pl-10`}
            placeholder="Search products by name or SKU…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </div>
        <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer">
          <input
            type="checkbox"
            checked={onlyLow}
            onChange={(e) => setOnlyLow(e.target.checked)}
            className="rounded accent-emerald-600"
          />
          Low stock only
        </label>
      </Card>

      {/* Product Table */}
      <Card className="overflow-hidden">
        {loading ? (
          <p className="p-8 text-center text-sm text-slate-400">Loading inventory…</p>
        ) : products.length === 0 ? (
          <EmptyState
            icon={<Package className="w-6 h-6" />}
            title="No products in inventory"
            subtitle="Add products with purchase and selling prices to enable automatic stock deduction and gross profit estimates."
            action={<Button onClick={() => setAddOpen(true)}>Add First Product</Button>}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 border-b border-slate-200 text-xs text-slate-500 uppercase">
                <tr>
                  <th className="px-4 py-3">Product</th>
                  <th className="px-4 py-3 text-right">Purchase ₹</th>
                  <th className="px-4 py-3 text-right">Selling ₹</th>
                  <th className="px-4 py-3 text-right">Stock</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {products.map((p) => (
                  <tr key={p.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3">
                      <p className="font-semibold text-slate-900">{p.name}</p>
                      <p className="text-xs text-slate-400">{p.sku ? `SKU: ${p.sku}` : p.unit}</p>
                    </td>
                    <td className="px-4 py-3 text-right text-slate-600">
                      {p.purchase_price ? formatINR(p.purchase_price) : "—"}
                    </td>
                    <td className="px-4 py-3 text-right font-semibold text-slate-900">
                      {p.selling_price ? formatINR(p.selling_price) : "—"}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Badge tone={p.is_low_stock ? "amber" : "emerald"}>
                        {p.stock_qty} {p.unit}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <Button size="sm" variant="ghost" onClick={() => openEdit(p)} title="Edit product">
                          <Pencil className="w-3.5 h-3.5" />
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => {
                            setStockProd(p);
                            setStockType("restock");
                            setStockQty("");
                            setErr(null);
                          }}
                        >
                          <ArrowDownUp className="w-3.5 h-3.5" /> Stock
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Movement History */}
      {movements.length > 0 && (
        <Card className="p-5">
          <h3 className="text-sm font-semibold text-slate-900 mb-3">Recent Inventory Movements</h3>
          <div className="divide-y divide-slate-100">
            {movements.slice(0, 12).map((m) => (
              <div key={m.id} className="py-2.5 flex items-center justify-between text-xs">
                <div>
                  <span className="font-semibold text-slate-900">{m.product_name}</span>
                  <span className="text-slate-400 ml-2">{m.reason}</span>
                  {m.note && <span className="text-slate-500 ml-2">· {m.note}</span>}
                </div>
                <div className="flex items-center gap-3">
                  <span className={Number(m.delta_qty) >= 0 ? "text-emerald-700 font-semibold" : "text-rose-600 font-semibold"}>
                    {Number(m.delta_qty) > 0 ? `+${m.delta_qty}` : m.delta_qty}
                  </span>
                  <span className="text-slate-500">→ {m.stock_after}</span>
                  <span className="text-slate-400 hidden sm:inline">{formatDateTime(m.created_at)}</span>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Add / Edit Product Modal */}
      <Modal
        open={addOpen}
        onClose={() => {
          setAddOpen(false);
          setEditingProd(null);
        }}
        title={editingProd ? `Edit Product — ${editingProd.name}` : "Add Product"}
      >
        {err && <div className="mb-3 rounded-xl bg-rose-50 border border-rose-200 p-3 text-xs text-rose-700">{err}</div>}
        <form onSubmit={submitProduct} className="space-y-3.5">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={labelCls}>Product Name *</label>
              <input className={inputCls} required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. Basmati Rice 1kg" />
            </div>
            <div>
              <label className={labelCls}>SKU</label>
              <input className={inputCls} value={form.sku} onChange={(e) => setForm({ ...form, sku: e.target.value })} placeholder="Optional code" />
            </div>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className={labelCls}>Unit</label>
              <input className={inputCls} value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })} placeholder="pcs / kg / packet" />
            </div>
            <div>
              <label className={labelCls}>Purchase Price (₹)</label>
              <input className={inputCls} type="number" step="0.01" min="0" value={form.purchase_price} onChange={(e) => setForm({ ...form, purchase_price: e.target.value })} />
            </div>
            <div>
              <label className={labelCls}>Selling Price (₹)</label>
              <input className={inputCls} type="number" step="0.01" min="0" value={form.selling_price} onChange={(e) => setForm({ ...form, selling_price: e.target.value })} />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={labelCls}>Opening Stock</label>
              <input className={inputCls} type="number" step="0.001" min="0" value={form.stock_qty} onChange={(e) => setForm({ ...form, stock_qty: e.target.value })} />
            </div>
            <div>
              <label className={labelCls}>Low-Stock Alert At</label>
              <input className={inputCls} type="number" step="0.001" min="0" value={form.low_stock_threshold} onChange={(e) => setForm({ ...form, low_stock_threshold: e.target.value })} />
            </div>
          </div>
          <Button type="submit" loading={saving} className="w-full">
            Save Product
          </Button>
        </form>
      </Modal>

      {/* Update Stock Modal */}
      <Modal open={Boolean(stockProd)} onClose={() => setStockProd(null)} title={`Update Stock — ${stockProd?.name || ""}`}>
        {err && <div className="mb-3 rounded-xl bg-rose-50 border border-rose-200 p-3 text-xs text-rose-700">{err}</div>}
        <form onSubmit={submitStock} className="space-y-4">
          <p className="text-xs text-slate-500">
            Current stock: <strong>{stockProd?.stock_qty} {stockProd?.unit}</strong>
          </p>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={labelCls}>Action</label>
              <select className={inputCls} value={stockType} onChange={(e) => setStockType(e.target.value as typeof stockType)}>
                <option value="restock">Restock (+)</option>
                <option value="adjustment">Adjustment (+/-)</option>
                <option value="set">Set Exact Count</option>
              </select>
            </div>
            <div>
              <label className={labelCls}>Quantity *</label>
              <input className={inputCls} type="number" step="0.001" required value={stockQty} onChange={(e) => setStockQty(e.target.value)} />
            </div>
          </div>
          <div>
            <label className={labelCls}>Note</label>
            <input className={inputCls} value={stockNote} onChange={(e) => setStockNote(e.target.value)} placeholder="e.g. Supplier delivery" />
          </div>
          <Button type="submit" loading={saving} className="w-full">
            Apply Stock Change
          </Button>
        </form>
      </Modal>
    </div>
  );
}
