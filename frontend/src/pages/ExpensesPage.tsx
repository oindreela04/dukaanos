import React, { useEffect, useState } from "react";
import { Plus, Trash2, Wallet } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../lib/api";
import { formatDate, formatINR, todayISO } from "../lib/format";
import { Badge, Button, Card, EmptyState, Modal, PageHeader, inputCls, labelCls } from "../components/UI";
import type { Expense, ExpenseSummary } from "../types";

const CATEGORIES = ["rent", "electricity", "salary", "transport", "purchase", "maintenance", "tea_snacks", "other"];

export default function ExpensesPage() {
  const [expenses, setExpenses] = useState<Expense[]>([]);
  const [daySummary, setDaySummary] = useState<ExpenseSummary | null>(null);
  const [monthSummary, setMonthSummary] = useState<ExpenseSummary | null>(null);
  const [loading, setLoading] = useState(true);

  const [open, setOpen] = useState(false);
  const [idem, setIdem] = useState(() => crypto.randomUUID());
  const [category, setCategory] = useState("electricity");
  const [amount, setAmount] = useState("");
  const [expDate, setExpDate] = useState(todayISO());
  const [description, setDescription] = useState("");
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    Promise.all([api.listExpenses(), api.expenseSummary("day"), api.expenseSummary("month")])
      .then(([list, d, m]) => {
        setExpenses(list);
        setDaySummary(d);
        setMonthSummary(m);
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setSaving(true);
    try {
      await api.createExpense({ category, amount, expense_date: expDate, description: description || undefined }, idem);
      setOpen(false);
      setAmount("");
      setDescription("");
      load();
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "Failed to save expense");
    } finally {
      setSaving(false);
    }
  };

  const remove = async (id: number) => {
    if (!window.confirm("Delete this expense entry?")) return;
    await api.deleteExpense(id);
    load();
  };

  const chartData = (monthSummary?.by_category || []).map((c) => ({
    category: c.category.replace("_", " "),
    total: Number(c.total),
  }));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Expense Tracking"
        subtitle="Record daily shop expenses by category and monitor monthly outflow."
        right={
          <Button
            onClick={() => {
              setIdem(crypto.randomUUID());
              setErr(null);
              setOpen(true);
            }}
          >
            <Plus className="w-4 h-4" /> Add Expense
          </Button>
        }
      />

      <div className="grid sm:grid-cols-2 gap-4">
        <Card className="p-5">
          <p className="text-xs text-slate-500">Today&apos;s Expenses</p>
          <p className="text-2xl font-bold text-rose-600 mt-1">{daySummary ? formatINR(daySummary.total) : "—"}</p>
          <p className="text-xs text-slate-400 mt-0.5">{daySummary?.count ?? 0} entry(s)</p>
        </Card>
        <Card className="p-5">
          <p className="text-xs text-slate-500">This Month&apos;s Expenses</p>
          <p className="text-2xl font-bold text-slate-900 mt-1">{monthSummary ? formatINR(monthSummary.total) : "—"}</p>
          <p className="text-xs text-slate-400 mt-0.5">{monthSummary?.count ?? 0} entry(s)</p>
        </Card>
      </div>

      {chartData.length > 0 && (
        <Card className="p-5">
          <h3 className="text-sm font-semibold text-slate-900 mb-3">Monthly Breakdown by Category</h3>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 5, right: 10, left: -15, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="category" tick={{ fontSize: 11, fill: "#64748B" }} />
                <YAxis tick={{ fontSize: 11, fill: "#64748B" }} />
                <Tooltip formatter={(v: number) => formatINR(v)} />
                <Bar dataKey="total" name="Expenses" fill="#E11D48" radius={[8, 8, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      )}

      <Card className="overflow-hidden">
        {loading ? (
          <p className="p-8 text-center text-sm text-slate-400">Loading expenses…</p>
        ) : expenses.length === 0 ? (
          <EmptyState
            icon={<Wallet className="w-6 h-6" />}
            title="No expenses recorded"
            subtitle="Record electricity, rent, transport, or supplier expenses manually or by voice."
            action={<Button onClick={() => setOpen(true)}>Add Expense</Button>}
          />
        ) : (
          <div className="divide-y divide-slate-100">
            {expenses.map((e) => (
              <div key={e.id} className="px-5 py-3.5 flex items-center justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <Badge tone="rose">{e.category.replace("_", " ")}</Badge>
                    <span className="text-xs text-slate-400">{formatDate(e.expense_date)}</span>
                  </div>
                  {e.description && <p className="text-sm text-slate-700 mt-1">{e.description}</p>}
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-sm font-bold text-slate-900">{formatINR(e.amount)}</span>
                  <button onClick={() => remove(e.id)} className="text-slate-400 hover:text-rose-600 cursor-pointer" title="Delete">
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Modal open={open} onClose={() => setOpen(false)} title="Record Shop Expense">
        {err && <div className="mb-3 rounded-xl bg-rose-50 border border-rose-200 p-3 text-xs text-rose-700">{err}</div>}
        <form onSubmit={submit} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={labelCls}>Category</label>
              <select className={inputCls} value={category} onChange={(e) => setCategory(e.target.value)}>
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c.replace("_", " ").replace(/\b\w/g, (m) => m.toUpperCase())}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className={labelCls}>Date</label>
              <input className={inputCls} type="date" value={expDate} onChange={(e) => setExpDate(e.target.value)} />
            </div>
          </div>
          <div>
            <label className={labelCls}>Amount (₹) *</label>
            <input className={inputCls} type="number" step="0.01" min="0.01" required value={amount} onChange={(e) => setAmount(e.target.value)} />
          </div>
          <div>
            <label className={labelCls}>Description</label>
            <input className={inputCls} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="e.g. Monthly electricity bill" />
          </div>
          <Button type="submit" loading={saving} className="w-full">
            Save Expense
          </Button>
        </form>
      </Modal>
    </div>
  );
}
