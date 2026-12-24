import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowUpRight,
  BookOpen,
  IndianRupee,
  Mic,
  Package,
  Receipt,
  TrendingUp,
  Wallet,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../lib/api";
import { formatDateTime, formatINR } from "../lib/format";
import { useAuth } from "../context/AuthContext";
import { Badge, Button, Card, EmptyState, PageHeader } from "../components/UI";
import { getDesiGreeting, RangoliOrnament, ScrollReveal, Tilt3DCard, VoiceOrb3D } from "../components/Desi3D";
import type { Dashboard, TrendPoint } from "../types";

export default function DashboardPage() {
  const { shop, user } = useAuth();
  const [dash, setDash] = useState<Dashboard | null>(null);
  const [trends, setTrends] = useState<TrendPoint[]>([]);
  const [days, setDays] = useState<7 | 30>(7);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const greet = getDesiGreeting();

  useEffect(() => {
    setLoading(true);
    Promise.all([api.dashboard(), api.trends(days)])
      .then(([d, t]) => {
        setDash(d);
        setTrends(t);
        setError(null);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [days]);

  const chartData = trends.map((pt) => ({
    date: pt.date.slice(5),
    revenue: Number(pt.revenue),
    cash: Number(pt.cash_received),
    expenses: Number(pt.expenses),
  }));

  return (
    <div className="space-y-6">
      <PageHeader
        title={`${greet.bn} / ${greet.hi}, ${user?.name?.split(" ")[0] || "Shopkeeper"}!`}
        subtitle={`${shop?.name || "Your Shop"} · Live digital Bahi-Khata & AI command center`}
        right={
          <div className="flex gap-2">
            <Link to="/sales">
              <Button variant="ghost" size="sm">
                <Receipt className="w-4 h-4" /> New Sale
              </Button>
            </Link>
            <Link to="/voice">
              <Button size="sm" className="!bg-gradient-to-r from-orange-600 to-emerald-600 hover:from-orange-700 hover:to-emerald-700">
                <Mic className="w-4 h-4" /> Talk to DukaanOS
              </Button>
            </Link>
          </div>
        }
      />

      {/* Interactive 3D Desi Voice Assistant Hero Banner */}
      <ScrollReveal>
        <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-[#0B132B] via-[#172554] to-[#0A3A32] text-white p-6 sm:p-7 shadow-xl shadow-slate-900/15 border border-amber-400/20">
          <div className="absolute top-0 inset-x-0 h-1 toran-bar" />
          <div className="absolute -right-14 -top-14 text-amber-400/20">
            <RangoliOrnament className="w-64 h-64 animate-slow-spin" />
          </div>
          <div className="relative z-10 flex flex-col sm:flex-row sm:items-center justify-between gap-6">
            <div className="space-y-2 max-w-xl">
              <div className="inline-flex items-center gap-2 text-xs font-semibold px-3 py-1 rounded-full bg-amber-400/15 text-amber-300 border border-amber-400/25">
                <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                বাংলা · हिन्दी · English · Sarvam Voice AI
              </div>
              <h2 className="text-xl sm:text-2xl font-extrabold tracking-tight">
                Bolo aur hisaab pakka —{" "}
                <span className="text-amber-300">one conversation away.</span>
              </h2>
              <p className="text-xs sm:text-sm text-slate-300 leading-relaxed">
                Try saying: <span className="text-white font-medium">&ldquo;আজ রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি। সে ২০০ টাকা দিয়েছে।&rdquo;</span>
              </p>
              <div className="pt-1">
                <Link to="/voice">
                  <Button
                    size="md"
                    className="!bg-gradient-to-r from-amber-400 via-orange-400 to-emerald-400 !text-slate-950 font-bold hover:brightness-105 shadow-lg shadow-amber-500/25"
                  >
                    <Mic className="w-4 h-4" /> Launch 3D Voice Assistant
                  </Button>
                </Link>
              </div>
            </div>
            <Link to="/voice" className="self-center sm:self-auto shrink-0" aria-label="Open Voice Assistant">
              <VoiceOrb3D size="sm" />
            </Link>
          </div>
        </div>
      </ScrollReveal>

      {error && (
        <div className="rounded-xl bg-rose-50 border border-rose-200 p-4 text-sm text-rose-700">{error}</div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-3 gap-4">
        <KpiCard
          label="Today's Revenue"
          value={dash ? formatINR(dash.today.revenue) : "—"}
          sub={dash ? `${dash.today.sales_count} sale(s) · Credit: ${formatINR(dash.today.credit_given)}` : "Loading..."}
          icon={<IndianRupee className="w-5 h-5" />}
          tone="emerald"
        />
        <KpiCard
          label="Cash Received Today"
          value={dash ? formatINR(dash.today.cash_received) : "—"}
          sub="At-sale + udhaar collections"
          icon={<Receipt className="w-5 h-5" />}
          tone="teal"
        />
        <KpiCard
          label="Total Udhaar Outstanding"
          value={dash ? formatINR(dash.total_outstanding) : "—"}
          sub={dash ? `${dash.customers_with_dues} customer(s) with dues` : "Loading..."}
          icon={<BookOpen className="w-5 h-5" />}
          tone="amber"
          to="/ledger"
        />
        <KpiCard
          label="Today's Expenses"
          value={dash ? formatINR(dash.today.expenses) : "—"}
          sub={dash ? `This month: ${formatINR(dash.month.expenses)}` : "Loading..."}
          icon={<Wallet className="w-5 h-5" />}
          tone="rose"
          to="/expenses"
        />
        <KpiCard
          label="Est. Gross Profit (Today)"
          value={dash ? formatINR(dash.today.estimated_gross_profit) : "—"}
          sub={
            dash
              ? `Cost tracked on ${dash.today.cost_coverage_pct}% of today's revenue`
              : "Based on purchase prices"
          }
          icon={<TrendingUp className="w-5 h-5" />}
          tone="emerald"
        />
        <KpiCard
          label="This Month's Revenue"
          value={dash ? formatINR(dash.month.revenue) : "—"}
          sub={dash ? `Est. gross profit: ${formatINR(dash.month.estimated_gross_profit)}` : "Loading..."}
          icon={<TrendingUp className="w-5 h-5" />}
          tone="slate"
          to="/reports"
        />
        <KpiCard
          label="Total Customers"
          value={dash ? String(dash.total_customers) : "—"}
          sub={dash ? `${dash.customers_with_dues} with active udhaar` : "Loading..."}
          icon={<BookOpen className="w-5 h-5" />}
          tone="teal"
          to="/ledger"
        />
        <KpiCard
          label="Total Products"
          value={dash ? String(dash.total_products) : "—"}
          sub={dash ? `${dash.low_stock.length} low-stock alert(s)` : "Loading..."}
          icon={<Package className="w-5 h-5" />}
          tone="emerald"
          to="/inventory"
        />
      </div>

      {/* Trend Chart */}
      <Card className="p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Revenue vs Cash Received vs Expenses</h3>
            <p className="text-xs text-slate-500">Revenue and cash received are tracked separately</p>
          </div>
          <div className="flex rounded-lg bg-slate-100 p-0.5 text-xs">
            {([7, 30] as const).map((d) => (
              <button
                key={d}
                onClick={() => setDays(d)}
                className={`px-3 py-1 rounded-md font-medium cursor-pointer ${
                  days === d ? "bg-white text-slate-900 shadow-xs" : "text-slate-500"
                }`}
              >
                {d} days
              </button>
            ))}
          </div>
        </div>
        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData} margin={{ top: 5, right: 10, left: -15, bottom: 0 }}>
              <defs>
                <linearGradient id="revGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#059669" stopOpacity={0.25} />
                  <stop offset="95%" stopColor="#059669" stopOpacity={0} />
                </linearGradient>
                <linearGradient id="cashGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#0D9488" stopOpacity={0.2} />
                  <stop offset="95%" stopColor="#0D9488" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
              <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#64748B" }} />
              <YAxis tick={{ fontSize: 11, fill: "#64748B" }} />
              <Tooltip
                formatter={(v: number) => formatINR(v)}
                contentStyle={{ borderRadius: 12, borderColor: "#E2E8F0", fontSize: 12 }}
              />
              <Area type="monotone" dataKey="revenue" name="Revenue" stroke="#059669" strokeWidth={2} fill="url(#revGrad)" />
              <Area type="monotone" dataKey="cash" name="Cash Received" stroke="#0D9488" strokeWidth={2} fill="url(#cashGrad)" />
              <Area type="monotone" dataKey="expenses" name="Expenses" stroke="#E11D48" strokeWidth={1.5} fill="none" />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </Card>

      {/* Bottom 2 columns: Recent Transactions & Low Stock Alerts */}
      <div className="grid lg:grid-cols-2 gap-5">
        <Card className="p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-slate-900">Recent Transactions</h3>
            <Link to="/sales" className="text-xs font-medium text-emerald-700 hover:underline flex items-center gap-0.5">
              View sales <ArrowUpRight className="w-3.5 h-3.5" />
            </Link>
          </div>
          {loading ? (
            <p className="text-xs text-slate-400 py-8 text-center">Loading...</p>
          ) : !dash?.recent_transactions.length ? (
            <EmptyState
              icon={<Receipt className="w-5 h-5" />}
              title="No transactions yet"
              subtitle="Record your first sale using the Voice Assistant or Sales page."
              action={
                <Link to="/voice">
                  <Button size="sm">Start with Voice</Button>
                </Link>
              }
            />
          ) : (
            <div className="divide-y divide-slate-100">
              {dash.recent_transactions.map((t) => (
                <div key={`${t.kind}-${t.id}`} className="py-3 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-slate-900 truncate">{t.title}</p>
                    <p className="text-xs text-slate-400">{formatDateTime(t.created_at)}</p>
                  </div>
                  <div className="text-right shrink-0">
                    <p
                      className={`text-sm font-semibold ${
                        t.kind === "expense" ? "text-rose-600" : t.kind === "payment" ? "text-teal-700" : "text-slate-900"
                      }`}
                    >
                      {t.kind === "expense" ? "-" : "+"}
                      {formatINR(t.amount)}
                    </p>
                    <Badge tone={t.kind === "expense" ? "rose" : t.kind === "payment" ? "teal" : "emerald"}>
                      {t.kind}
                    </Badge>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card className="p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
              <AlertTriangle className="w-4 h-4 text-amber-500" /> Low-Stock Alerts
            </h3>
            <Link to="/inventory" className="text-xs font-medium text-emerald-700 hover:underline flex items-center gap-0.5">
              Manage stock <ArrowUpRight className="w-3.5 h-3.5" />
            </Link>
          </div>
          {loading ? (
            <p className="text-xs text-slate-400 py-8 text-center">Loading...</p>
          ) : !dash?.low_stock.length ? (
            <EmptyState
              icon={<Package className="w-5 h-5" />}
              title="Stock levels look healthy"
              subtitle="Products at or below their low-stock threshold will appear here with restock suggestions."
            />
          ) : (
            <div className="divide-y divide-slate-100">
              {dash.low_stock.map((p) => (
                <div key={p.id} className="py-3 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-slate-900 truncate">{p.name}</p>
                    <p className="text-xs text-slate-500">
                      Threshold: {p.low_stock_threshold} {p.unit} · Suggested restock: +{p.suggested_restock_qty} {p.unit}
                    </p>
                  </div>
                  <Badge tone="amber">
                    {p.stock_qty} {p.unit} left
                  </Badge>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}

function KpiCard({
  label,
  value,
  sub,
  icon,
  tone,
  to,
}: {
  label: string;
  value: string;
  sub: string;
  icon: React.ReactNode;
  tone: "emerald" | "teal" | "amber" | "rose" | "slate";
  to?: string;
}) {
  const colors = {
    emerald: "bg-emerald-50 text-emerald-700",
    teal: "bg-teal-50 text-teal-700",
    amber: "bg-amber-50 text-amber-700",
    rose: "bg-rose-50 text-rose-700",
    slate: "bg-slate-100 text-slate-700",
  };
  const body = (
    <Tilt3DCard maxTilt={7} className="p-4 sm:p-5 h-full">
      <div className="flex items-start justify-between gap-2">
        <p className="text-xs font-semibold text-slate-500">{label}</p>
        <div className={`w-9 h-9 rounded-xl flex items-center justify-center shrink-0 ${colors[tone]}`}>
          {icon}
        </div>
      </div>
      <p className="text-xl sm:text-2xl font-extrabold text-slate-900 mt-2 tracking-tight">{value}</p>
      <p className="text-[11px] text-slate-500 mt-1 leading-snug">{sub}</p>
    </Tilt3DCard>
  );
  return to ? <Link to={to}>{body}</Link> : body;
}
