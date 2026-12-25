import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import {
  AlertTriangle,
  ArrowUpRight,
  BarChart3,
  BookOpen,
  Flame,
  IndianRupee,
  Mic,
  Package,
  Receipt,
  Sparkles,
  TrendingUp,
  Users,
  Wallet,
  Zap,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../lib/api";
import { formatDateTime, formatINR } from "../lib/format";
import { useAuth } from "../context/AuthContext";
import { Badge, Button, Card, EmptyState } from "../components/UI";
import { getDesiGreeting, RangoliOrnament, ScrollReveal, Tilt3DCard, VoiceOrb3D } from "../components/Desi3D";
import type { Dashboard, TrendPoint } from "../types";

const HERO_PROMPTS = [
  {
    id: "bn",
    label: "বাংলা",
    phrase: "আজ রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি। সে ২০০ টাকা দিয়েছে।",
    tag: "Sale ₹500 · Paid ₹200 · Udhaar ₹300",
  },
  {
    id: "hi",
    label: "हिन्दी",
    phrase: "राहुल के पास कितने रुपये उधार बाकी हैं?",
    tag: "Instant DB Udhaar Check",
  },
  {
    id: "en",
    label: "Hinglish",
    phrase: "Aaj ka total sales aur low stock items batao!",
    tag: "Live Business Intelligence",
  },
];

const QUICK_ACTIONS = [
  {
    to: "/voice",
    title: "Bolo & Bill",
    sub: "Voice AI in 3 languages",
    emoji: "🎙️",
    bg: "bg-[#FFB703]",
    text: "text-[#14121F]",
  },
  {
    to: "/sales",
    title: "Quick Sale",
    sub: "Create bill + receipt",
    emoji: "🧾",
    bg: "bg-[#00C48C]",
    text: "text-[#14121F]",
  },
  {
    to: "/ledger",
    title: "Udhaar Vasooli",
    sub: "Khata & reminders",
    emoji: "📒",
    bg: "bg-[#FF5D22]",
    text: "text-white",
  },
  {
    to: "/inventory",
    title: "Stock Radar",
    sub: "Restock alerts",
    emoji: "📦",
    bg: "bg-[#4F46E5]",
    text: "text-white",
  },
];

export default function DashboardPage() {
  const { shop, user } = useAuth();
  const [dash, setDash] = useState<Dashboard | null>(null);
  const [trends, setTrends] = useState<TrendPoint[]>([]);
  const [days, setDays] = useState<7 | 30>(7);
  const [kpiPeriod, setKpiPeriod] = useState<"today" | "month">("today");
  const [chartMode, setChartMode] = useState<"area" | "bar">("area");
  const [seriesVisible, setSeriesVisible] = useState({ revenue: true, cash: true, expenses: true });
  const [txnFilter, setTxnFilter] = useState<"all" | "sale" | "payment" | "expense">("all");
  const [promptIdx, setPromptIdx] = useState(0);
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

  const activeSummary = dash ? (kpiPeriod === "today" ? dash.today : dash.month) : null;
  const revNum = activeSummary ? Number(activeSummary.revenue) : 0;
  const cashNum = activeSummary ? Number(activeSummary.cash_received) : 0;
  const cashPct = revNum > 0 ? Math.min(100, Math.round((cashNum / revNum) * 100)) : 0;

  const filteredTxns = (dash?.recent_transactions || []).filter((t) =>
    txnFilter === "all" ? true : t.kind === txnFilter
  );

  const activePrompt = HERO_PROMPTS[promptIdx];

  const tickerItems = [
    `🏪 ${shop?.name || "Your Dukaan"} LIVE`,
    `💰 Today's Revenue: ${dash ? formatINR(dash.today.revenue) : "—"}`,
    `💵 Cash In: ${dash ? formatINR(dash.today.cash_received) : "—"}`,
    `📒 Total Udhaar: ${dash ? formatINR(dash.total_outstanding) : "—"}`,
    `📦 Low-Stock Alerts: ${dash ? dash.low_stock.length : 0}`,
    `⚡ Sarvam 4-Model AI: Saaras · Prism · 105B · Bulbul`,
  ];

  return (
    <div className="space-y-6">
      {/* Live Desi Marquee Ticker Strip */}
      <div className="overflow-hidden rounded-2xl bg-[#14121F] text-[#FFF9ED] border-2 border-[#14121F] shadow-[3px_3px_0_#FFB703] py-2">
        <div className="animate-marquee flex items-center gap-8 text-xs font-extrabold tracking-wide">
          {[...tickerItems, ...tickerItems].map((item, idx) => (
            <span key={idx} className="inline-flex items-center gap-2 whitespace-nowrap">
              <span className="text-[#FFB703]">✦</span>
              <span>{item}</span>
            </span>
          ))}
        </div>
      </div>

      {/* Playful Greeting Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[#FFB703]/30 border-2 border-[#14121F] text-xs font-extrabold text-[#14121F] mb-2">
            <Flame className="w-3.5 h-3.5 text-[#FF5D22]" />
            <span>{greet.bn} · {greet.hi}</span>
          </div>
          <h1 className="font-display text-3xl sm:text-4xl font-extrabold tracking-tight text-[#14121F]">
            Namaste, {user?.name?.split(" ")[0] || "Boss"}! 👋
          </h1>
          <p className="text-sm font-semibold text-[#5B5870] mt-0.5">
            {shop?.name || "Your Shop"} · Your digital Bahi-Khata is buzzing live
          </p>
        </div>

        <div className="flex items-center gap-2.5 flex-wrap">
          <Link to="/sales">
            <Button variant="ghost" size="sm">
              <Receipt className="w-4 h-4" /> New Bill
            </Button>
          </Link>
          <Link to="/voice">
            <Button size="sm" className="!bg-[#FFB703] hover:!bg-[#FFC533] !text-[#14121F]">
              <Mic className="w-4 h-4" /> Bolke Bill Banao
            </Button>
          </Link>
        </div>
      </div>

      {/* Interactive Desi Gen-Z Voice Hero Banner */}
      <ScrollReveal>
        <div className="relative overflow-hidden rounded-3xl bg-[#14121F] text-[#FFF9ED] p-6 sm:p-7 border-2 border-[#14121F] shadow-[6px_6px_0_#FF5D22]">
          <div className="absolute top-0 inset-x-0 h-2 toran-bar" />
          <div className="absolute -right-14 -top-14 text-[#FFB703]/20">
            <RangoliOrnament className="w-64 h-64 animate-slow-spin" />
          </div>
          <div className="relative z-10 flex flex-col lg:flex-row lg:items-center justify-between gap-6">
            <div className="space-y-3.5 max-w-xl">
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-extrabold px-3 py-1 rounded-full bg-[#00C48C] text-[#14121F]">
                  <Sparkles className="w-3.5 h-3.5" /> Sarvam Voice AI
                </span>
                <div className="inline-flex rounded-full bg-white/10 p-0.5 border border-white/15">
                  {HERO_PROMPTS.map((p, idx) => (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => setPromptIdx(idx)}
                      className={`px-3 py-0.5 rounded-full text-xs font-extrabold cursor-pointer transition ${
                        promptIdx === idx ? "bg-[#FFB703] text-[#14121F]" : "text-slate-300 hover:text-white"
                      }`}
                    >
                      {p.label}
                    </button>
                  ))}
                </div>
              </div>

              <h2 className="font-display text-2xl sm:text-3xl font-extrabold tracking-tight leading-tight">
                Bolo aur hisaab pakka —{" "}
                <span className="text-[#FFB703]">no typing headache!</span>
              </h2>

              <AnimatePresence mode="wait">
                <motion.div
                  key={activePrompt.id}
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  transition={{ duration: 0.18 }}
                  className="rounded-2xl bg-white/10 border border-white/15 px-4 py-3"
                >
                  <p className="text-sm sm:text-base font-bold text-white">
                    &ldquo;{activePrompt.phrase}&rdquo;
                  </p>
                  <p className="text-[11px] font-bold text-[#7BF1A8] mt-1 flex items-center gap-1.5">
                    <Zap className="w-3.5 h-3.5 text-[#FFB703]" /> {activePrompt.tag}
                  </p>
                </motion.div>
              </AnimatePresence>

              <div className="pt-1 flex flex-wrap gap-3">
                <Link to="/voice">
                  <Button
                    size="md"
                    className="!bg-[#FFB703] hover:!bg-[#FFC533] !text-[#14121F] !shadow-[3px_3px_0_#00C48C]"
                  >
                    <Mic className="w-4 h-4" /> Launch Voice Assistant
                  </Button>
                </Link>
                <Link to="/ledger">
                  <Button
                    size="md"
                    variant="secondary"
                    className="!bg-white/10 !text-white !border-white/30 hover:!bg-white/20 !shadow-none"
                  >
                    📒 Open Udhaar Khata
                  </Button>
                </Link>
              </div>
            </div>

            <Link to="/voice" className="self-center lg:self-auto shrink-0" aria-label="Open Voice Assistant">
              <VoiceOrb3D size="sm" />
            </Link>
          </div>
        </div>
      </ScrollReveal>

      {/* Playful Quick Actions Sticker Dock */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        {QUICK_ACTIONS.map((a) => (
          <Link key={a.to} to={a.to}>
            <motion.div
              whileHover={{ y: -4, rotate: -0.8 }}
              whileTap={{ scale: 0.97 }}
              className={`rounded-3xl border-2 border-[#14121F] shadow-[4px_4px_0_#14121F] p-4 flex items-center gap-3.5 cursor-pointer ${a.bg} ${a.text}`}
            >
              <span className="text-2xl sm:text-3xl bg-white/90 w-12 h-12 rounded-2xl border-2 border-[#14121F] flex items-center justify-center shrink-0">
                {a.emoji}
              </span>
              <div className="min-w-0">
                <p className="font-display text-base font-extrabold leading-tight truncate">{a.title}</p>
                <p className="text-[11px] font-bold opacity-85 truncate mt-0.5">{a.sub}</p>
              </div>
            </motion.div>
          </Link>
        ))}
      </div>

      {error && (
        <div className="rounded-2xl bg-[#FFE4E6] border-2 border-[#14121F] p-4 text-sm font-bold text-[#9F1239]">
          {error}
        </div>
      )}

      {/* Interactive KPI Bento Deck with Today / This Month Toggle */}
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="font-display text-xl font-extrabold text-[#14121F] flex items-center gap-2">
            <span>📊</span> Shop Scorecard
          </h3>
          <div className="inline-flex rounded-2xl bg-[#FFF2D6] border-2 border-[#14121F] p-1">
            {(
              [
                { id: "today", label: "☀️ Aaj ka Hisaab" },
                { id: "month", label: "📅 Is Mahine ka Score" },
              ] as const
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setKpiPeriod(tab.id)}
                className={`px-3.5 py-1.5 rounded-xl text-xs font-extrabold cursor-pointer transition ${
                  kpiPeriod === tab.id
                    ? "bg-[#14121F] text-[#FFB703]"
                    : "text-[#5B5870] hover:text-[#14121F]"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-2 lg:grid-cols-3 gap-4">
          <KpiCard
            label={kpiPeriod === "today" ? "Today's Revenue" : "Monthly Revenue"}
            value={activeSummary ? formatINR(activeSummary.revenue) : "—"}
            sub={
              activeSummary
                ? `${activeSummary.sales_count} sale(s) · Credit: ${formatINR(activeSummary.credit_given)}`
                : "Loading..."
            }
            icon={<IndianRupee className="w-5 h-5" />}
            accent="bg-[#D1FAE5]"
            progress={cashPct}
            progressLabel={`${cashPct}% collected in cash`}
          />
          <KpiCard
            label={kpiPeriod === "today" ? "Cash Received Today" : "Cash Received (Month)"}
            value={activeSummary ? formatINR(activeSummary.cash_received) : "—"}
            sub="At-sale + udhaar vasooli"
            icon={<Receipt className="w-5 h-5" />}
            accent="bg-[#CCFBF1]"
          />
          <KpiCard
            label="Total Udhaar Outstanding"
            value={dash ? formatINR(dash.total_outstanding) : "—"}
            sub={dash ? `${dash.customers_with_dues} customer(s) with dues` : "Loading..."}
            icon={<BookOpen className="w-5 h-5" />}
            accent="bg-[#FEF3C7]"
            to="/ledger"
          />
          <KpiCard
            label={kpiPeriod === "today" ? "Today's Kharcha" : "Monthly Kharcha"}
            value={activeSummary ? formatINR(activeSummary.expenses) : "—"}
            sub={dash ? `Total month: ${formatINR(dash.month.expenses)}` : "Loading..."}
            icon={<Wallet className="w-5 h-5" />}
            accent="bg-[#FFE4E6]"
            to="/expenses"
          />
          <KpiCard
            label={kpiPeriod === "today" ? "Est. Gross Profit (Today)" : "Est. Gross Profit (Month)"}
            value={activeSummary ? formatINR(activeSummary.estimated_gross_profit) : "—"}
            sub={
              activeSummary
                ? `Cost tracked on ${activeSummary.cost_coverage_pct}% of revenue`
                : "Based on purchase prices"
            }
            icon={<TrendingUp className="w-5 h-5" />}
            accent="bg-[#E0E7FF]"
            progress={activeSummary ? activeSummary.cost_coverage_pct : undefined}
            progressLabel={activeSummary ? `${activeSummary.cost_coverage_pct}% cost coverage` : undefined}
          />
          <KpiCard
            label="Customers & Stock"
            value={dash ? `${dash.total_customers} · ${dash.total_products}` : "—"}
            sub={dash ? `${dash.low_stock.length} low-stock alert(s) active` : "Loading..."}
            icon={<Users className="w-5 h-5" />}
            accent="bg-[#FCE7F3]"
            to="/inventory"
          />
        </div>
      </div>

      {/* Interactive Chart Studio */}
      <Card className="p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <h3 className="font-display text-lg font-extrabold text-[#14121F] flex items-center gap-2">
              <BarChart3 className="w-5 h-5 text-[#FF5D22]" /> Live Cashflow &amp; Sales Pulse
            </h3>
            <p className="text-xs font-medium text-[#5B5870]">
              Click any pill below to compare Revenue, Cash Received, and Expenses
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Chart Type Toggle */}
            <div className="flex rounded-xl bg-[#FFF2D6] border-2 border-[#14121F] p-0.5 text-xs font-extrabold">
              {(["area", "bar"] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setChartMode(m)}
                  className={`px-3 py-1 rounded-lg cursor-pointer capitalize ${
                    chartMode === m ? "bg-[#14121F] text-[#FFB703]" : "text-[#5B5870]"
                  }`}
                >
                  {m}
                </button>
              ))}
            </div>

            {/* Days Toggle */}
            <div className="flex rounded-xl bg-[#FFF2D6] border-2 border-[#14121F] p-0.5 text-xs font-extrabold">
              {([7, 30] as const).map((d) => (
                <button
                  key={d}
                  type="button"
                  onClick={() => setDays(d)}
                  className={`px-3 py-1 rounded-lg cursor-pointer ${
                    days === d ? "bg-[#FFB703] text-[#14121F]" : "text-[#5B5870]"
                  }`}
                >
                  {d}d
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Interactive Series Filter Pills */}
        <div className="flex flex-wrap gap-2 mb-4">
          {(
            [
              { key: "revenue", label: "Revenue", dot: "bg-[#00C48C]" },
              { key: "cash", label: "Cash Received", dot: "bg-[#4F46E5]" },
              { key: "expenses", label: "Expenses", dot: "bg-[#FF2E93]" },
            ] as const
          ).map((s) => {
            const on = seriesVisible[s.key];
            return (
              <button
                key={s.key}
                type="button"
                onClick={() => setSeriesVisible((prev) => ({ ...prev, [s.key]: !prev[s.key] }))}
                className={`inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs font-extrabold border-2 border-[#14121F] cursor-pointer transition ${
                  on ? "bg-white text-[#14121F] shadow-[2px_2px_0_#14121F]" : "bg-slate-100 text-slate-400 opacity-60"
                }`}
              >
                <span className={`w-2.5 h-2.5 rounded-full ${s.dot}`} />
                {s.label}
              </button>
            );
          })}
        </div>

        <div className="h-68 w-full">
          <ResponsiveContainer width="100%" height="100%">
            {chartMode === "area" ? (
              <AreaChart data={chartData} margin={{ top: 6, right: 10, left: -12, bottom: 0 }}>
                <defs>
                  <linearGradient id="revGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#00C48C" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#00C48C" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="cashGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#4F46E5" stopOpacity={0.28} />
                    <stop offset="95%" stopColor="#4F46E5" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="4 4" stroke="#E7DEC8" />
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#5B5870", fontWeight: 700 }} />
                <YAxis tick={{ fontSize: 11, fill: "#5B5870", fontWeight: 700 }} />
                <Tooltip
                  formatter={(v: number) => formatINR(v)}
                  contentStyle={{
                    borderRadius: 16,
                    border: "2px solid #14121F",
                    boxShadow: "4px 4px 0 #14121F",
                    fontSize: 12,
                    fontWeight: 700,
                  }}
                />
                {seriesVisible.revenue && (
                  <Area type="monotone" dataKey="revenue" name="Revenue" stroke="#00C48C" strokeWidth={3} fill="url(#revGrad)" />
                )}
                {seriesVisible.cash && (
                  <Area type="monotone" dataKey="cash" name="Cash Received" stroke="#4F46E5" strokeWidth={2.5} fill="url(#cashGrad)" />
                )}
                {seriesVisible.expenses && (
                  <Area type="monotone" dataKey="expenses" name="Expenses" stroke="#FF2E93" strokeWidth={2.5} fill="none" />
                )}
              </AreaChart>
            ) : (
              <BarChart data={chartData} margin={{ top: 6, right: 10, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="4 4" stroke="#E7DEC8" />
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#5B5870", fontWeight: 700 }} />
                <YAxis tick={{ fontSize: 11, fill: "#5B5870", fontWeight: 700 }} />
                <Tooltip
                  formatter={(v: number) => formatINR(v)}
                  contentStyle={{
                    borderRadius: 16,
                    border: "2px solid #14121F",
                    boxShadow: "4px 4px 0 #14121F",
                    fontSize: 12,
                    fontWeight: 700,
                  }}
                />
                {seriesVisible.revenue && <Bar dataKey="revenue" name="Revenue" fill="#00C48C" radius={[8, 8, 0, 0]} />}
                {seriesVisible.cash && <Bar dataKey="cash" name="Cash Received" fill="#4F46E5" radius={[8, 8, 0, 0]} />}
                {seriesVisible.expenses && <Bar dataKey="expenses" name="Expenses" fill="#FF2E93" radius={[8, 8, 0, 0]} />}
              </BarChart>
            )}
          </ResponsiveContainer>
        </div>
      </Card>

      {/* Bottom 2 columns: Filterable Recent Transactions & Low Stock Radar */}
      <div className="grid lg:grid-cols-2 gap-5">
        <Card className="p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <h3 className="font-display text-base font-extrabold text-[#14121F]">⚡ Recent Transactions</h3>
            <Link to="/sales" className="text-xs font-extrabold text-[#FF5D22] hover:underline flex items-center gap-0.5">
              All sales <ArrowUpRight className="w-3.5 h-3.5" />
            </Link>
          </div>

          <div className="flex gap-1.5 mb-3 flex-wrap">
            {(["all", "sale", "payment", "expense"] as const).map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => setTxnFilter(f)}
                className={`px-2.5 py-1 rounded-full text-[11px] font-extrabold capitalize border-[1.5px] border-[#14121F] cursor-pointer transition ${
                  txnFilter === f ? "bg-[#FFB703] text-[#14121F]" : "bg-[#FFFDF7] text-[#5B5870] hover:bg-[#FFF2D6]"
                }`}
              >
                {f}
              </button>
            ))}
          </div>

          {loading ? (
            <p className="text-xs font-bold text-[#5B5870] py-8 text-center">Loading...</p>
          ) : !filteredTxns.length ? (
            <EmptyState
              icon={<Receipt className="w-5 h-5" />}
              title="No matching transactions"
              subtitle="Record a sale or payment with Voice AI or the Sales page."
              action={
                <Link to="/voice">
                  <Button size="sm">🎙️ Start with Voice</Button>
                </Link>
              }
            />
          ) : (
            <div className="divide-y-2 divide-[#14121F]/10">
              {filteredTxns.map((t) => (
                <div key={`${t.kind}-${t.id}`} className="py-3 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-sm font-bold text-[#14121F] truncate">{t.title}</p>
                    <p className="text-[11px] font-medium text-[#5B5870]">{formatDateTime(t.created_at)}</p>
                  </div>
                  <div className="text-right shrink-0">
                    <p
                      className={`font-display text-sm font-extrabold ${
                        t.kind === "expense"
                          ? "text-[#E11D48]"
                          : t.kind === "payment"
                          ? "text-[#0D9488]"
                          : "text-[#14121F]"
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
            <h3 className="font-display text-base font-extrabold text-[#14121F] flex items-center gap-1.5">
              <AlertTriangle className="w-4 h-4 text-[#FF5D22]" /> Low-Stock Radar
            </h3>
            <Link to="/inventory" className="text-xs font-extrabold text-[#FF5D22] hover:underline flex items-center gap-0.5">
              Restock now <ArrowUpRight className="w-3.5 h-3.5" />
            </Link>
          </div>
          {loading ? (
            <p className="text-xs font-bold text-[#5B5870] py-8 text-center">Loading...</p>
          ) : !dash?.low_stock.length ? (
            <EmptyState
              icon={<Package className="w-5 h-5" />}
              title="All shelves stocked! 🎉"
              subtitle="Products dipping below their threshold appear here with smart restock suggestions."
            />
          ) : (
            <div className="space-y-3">
              {dash.low_stock.map((p) => {
                const qty = Number(p.stock_qty);
                const thresh = Math.max(1, Number(p.low_stock_threshold));
                const pct = Math.min(100, Math.round((qty / thresh) * 100));
                return (
                  <div
                    key={p.id}
                    className="p-3 rounded-2xl bg-[#FFF9ED] border-2 border-[#14121F]/80 space-y-2"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-sm font-extrabold text-[#14121F] truncate">{p.name}</p>
                      <Badge tone="amber">
                        {p.stock_qty} {p.unit} left
                      </Badge>
                    </div>
                    <div className="w-full h-2 rounded-full bg-white border border-[#14121F] overflow-hidden">
                      <div
                        className="h-full bg-gradient-to-r from-[#FF2E93] to-[#FFB703]"
                        style={{ width: `${Math.max(8, pct)}%` }}
                      />
                    </div>
                    <p className="text-[11px] font-semibold text-[#5B5870]">
                      Threshold: {p.low_stock_threshold} {p.unit} · Suggested restock:{" "}
                      <span className="text-[#14121F] font-extrabold">
                        +{p.suggested_restock_qty} {p.unit}
                      </span>
                    </p>
                  </div>
                );
              })}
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
  accent,
  to,
  progress,
  progressLabel,
}: {
  label: string;
  value: string;
  sub: string;
  icon: React.ReactNode;
  accent: string;
  to?: string;
  progress?: number;
  progressLabel?: string;
}) {
  const body = (
    <Tilt3DCard maxTilt={7} className="p-4 sm:p-5 h-full flex flex-col justify-between">
      <div>
        <div className="flex items-start justify-between gap-2">
          <p className="text-xs font-extrabold uppercase tracking-wide text-[#5B5870]">{label}</p>
          <div
            className={`w-10 h-10 rounded-2xl border-2 border-[#14121F] shadow-[2px_2px_0_#14121F] flex items-center justify-center shrink-0 text-[#14121F] ${accent}`}
          >
            {icon}
          </div>
        </div>
        <p className="font-display text-2xl sm:text-3xl font-extrabold text-[#14121F] mt-2.5 tracking-tight">
          {value}
        </p>
        <p className="text-[11px] font-semibold text-[#5B5870] mt-1 leading-snug">{sub}</p>
      </div>
      {progress !== undefined && (
        <div className="mt-3 pt-2.5 border-t border-[#14121F]/10">
          <div className="w-full h-2 rounded-full bg-[#FFF2D6] border border-[#14121F] overflow-hidden">
            <div className="h-full bg-[#00C48C]" style={{ width: `${Math.min(100, Math.max(4, progress))}%` }} />
          </div>
          {progressLabel && <p className="text-[10px] font-bold text-[#14121F] mt-1">{progressLabel}</p>}
        </div>
      )}
    </Tilt3DCard>
  );
  return to ? <Link to={to}>{body}</Link> : body;
}
