import React, { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../lib/api";
import { currentMonthISO, formatINR, todayISO } from "../lib/format";
import { Card, PageHeader, inputCls } from "../components/UI";
import type { DailyReport, MonthlyReport, OutstandingReport } from "../types";

export default function ReportsPage() {
  const [dateStr, setDateStr] = useState(todayISO());
  const [monthStr, setMonthStr] = useState(currentMonthISO());
  const [daily, setDaily] = useState<DailyReport | null>(null);
  const [monthly, setMonthly] = useState<MonthlyReport | null>(null);
  const [outstanding, setOutstanding] = useState<OutstandingReport | null>(null);

  useEffect(() => {
    api.dailyReport(dateStr).then(setDaily).catch(() => {});
  }, [dateStr]);

  useEffect(() => {
    api.monthlyReport(monthStr).then(setMonthly).catch(() => {});
  }, [monthStr]);

  useEffect(() => {
    api.outstandingReport().then(setOutstanding).catch(() => {});
  }, []);

  const chartData = (monthly?.daily || []).map((d) => ({
    day: d.date.slice(8),
    revenue: Number(d.revenue),
    cash: Number(d.cash_received),
    expenses: Number(d.expenses),
  }));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Business Intelligence & Reports"
        subtitle="100% database-computed reports. Revenue, cash received, credit given, expenses, and estimated gross profit are always kept distinct."
      />

      {/* Metric Definitions */}
      <Card className="p-4 bg-slate-900 text-slate-200 border-0 text-xs grid sm:grid-cols-4 gap-3">
        <div>
          <span className="font-semibold text-emerald-400">Revenue:</span> Total value of completed sales (cash + credit).
        </div>
        <div>
          <span className="font-semibold text-teal-300">Cash Received:</span> Actual money collected (at-sale + udhaar payments).
        </div>
        <div>
          <span className="font-semibold text-amber-300">Credit Given:</span> Portion of sales not paid at checkout.
        </div>
        <div>
          <span className="font-semibold text-white">Est. Gross Profit:</span> Revenue minus purchase cost (only for items with cost set).
        </div>
      </Card>

      {/* Daily Report */}
      <Card className="p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-base font-bold text-slate-900">Daily Report</h2>
          <input type="date" className={`${inputCls} w-auto`} value={dateStr} onChange={(e) => setDateStr(e.target.value)} />
        </div>
        {daily && (
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
            <Stat label="Revenue" value={formatINR(daily.revenue)} />
            <Stat label="Cash Received" value={formatINR(daily.cash_received)} tone="emerald" />
            <Stat label="Credit Given" value={formatINR(daily.credit_given)} tone="amber" />
            <Stat label="Expenses" value={formatINR(daily.expenses)} tone="rose" />
            <Stat
              label={`Est. Gross Profit (${daily.cost_coverage_pct}% costed)`}
              value={formatINR(daily.estimated_gross_profit)}
              tone="emerald"
            />
          </div>
        )}
      </Card>

      {/* Monthly Report */}
      <Card className="p-5 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-base font-bold text-slate-900">Monthly Report</h2>
          <input type="month" className={`${inputCls} w-auto`} value={monthStr} onChange={(e) => setMonthStr(e.target.value)} />
        </div>
        {monthly && (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
              <Stat label="Month Revenue" value={formatINR(monthly.revenue)} />
              <Stat label="Cash Received" value={formatINR(monthly.cash_received)} tone="emerald" />
              <Stat label="Credit Given" value={formatINR(monthly.credit_given)} tone="amber" />
              <Stat label="Expenses" value={formatINR(monthly.expenses)} tone="rose" />
              <Stat
                label={`Est. Gross Profit (${monthly.cost_coverage_pct}%)`}
                value={formatINR(monthly.estimated_gross_profit)}
                tone="emerald"
              />
            </div>

            {chartData.length > 0 && (
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} margin={{ top: 5, right: 10, left: -15, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="day" tick={{ fontSize: 11, fill: "#64748B" }} />
                    <YAxis tick={{ fontSize: 11, fill: "#64748B" }} />
                    <Tooltip formatter={(v: number) => formatINR(v)} />
                    <Bar dataKey="revenue" name="Revenue" fill="#059669" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="cash" name="Cash Received" fill="#0D9488" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="expenses" name="Expenses" fill="#E11D48" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}

            <div className="grid lg:grid-cols-2 gap-5 pt-2">
              <div>
                <h3 className="text-sm font-semibold text-slate-900 mb-2">Best-Selling Products ({monthly.month})</h3>
                {monthly.top_products.length === 0 ? (
                  <p className="text-xs text-slate-400">No product sales in this month.</p>
                ) : (
                  <div className="divide-y divide-slate-100 text-sm">
                    {monthly.top_products.map((p, i) => (
                      <div key={i} className="py-2 flex items-center justify-between">
                        <div>
                          <p className="font-medium text-slate-900">{p.name}</p>
                          <p className="text-xs text-slate-400">Qty sold: {p.qty_sold}</p>
                        </div>
                        <div className="text-right">
                          <p className="font-semibold text-slate-900">{formatINR(p.revenue)}</p>
                          {p.estimated_gross_profit && (
                            <p className="text-[11px] text-emerald-700">Est. GP: {formatINR(p.estimated_gross_profit)}</p>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div>
                <h3 className="text-sm font-semibold text-slate-900 mb-2">
                  Outstanding Udhaar ({outstanding ? formatINR(outstanding.total) : "—"})
                </h3>
                {!outstanding?.customers.length ? (
                  <p className="text-xs text-slate-400">No customers have outstanding dues.</p>
                ) : (
                  <div className="divide-y divide-slate-100 text-sm">
                    {outstanding.customers.slice(0, 10).map((c) => (
                      <div key={c.id} className="py-2 flex items-center justify-between">
                        <div>
                          <p className="font-medium text-slate-900">{c.name}</p>
                          <p className="text-xs text-slate-400">{c.phone || "No phone"}</p>
                        </div>
                        <span className="font-semibold text-amber-700">{formatINR(c.outstanding)}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </>
        )}
      </Card>
    </div>
  );
}

function Stat({ label, value, tone }: { label: string; value: string; tone?: "emerald" | "amber" | "rose" }) {
  const c =
    tone === "emerald"
      ? "text-emerald-700"
      : tone === "amber"
      ? "text-amber-700"
      : tone === "rose"
      ? "text-rose-600"
      : "text-slate-900";
  return (
    <div className="rounded-xl bg-slate-50 border border-slate-200/70 p-3">
      <p className="text-[11px] text-slate-500">{label}</p>
      <p className={`text-lg font-bold mt-0.5 ${c}`}>{value}</p>
    </div>
  );
}
