import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Printer } from "lucide-react";
import { api } from "../lib/api";
import { formatDateTime, formatINR } from "../lib/format";
import { Button, Card } from "../components/UI";
import type { Receipt } from "../types";

export default function ReceiptPage() {
  const { id } = useParams();
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    api
      .getReceipt(Number(id))
      .then(setReceipt)
      .catch((e) => setErr(e.message));
  }, [id]);

  if (err) return <div className="p-6 text-rose-600">{err}</div>;
  if (!receipt) return <div className="p-6 text-slate-400">Loading receipt…</div>;

  const { shop, sale, customer } = receipt;

  return (
    <div className="max-w-lg mx-auto space-y-4">
      <div className="flex items-center justify-between no-print">
        <Link to="/sales" className="inline-flex items-center gap-1.5 text-sm text-slate-600 hover:text-slate-900">
          <ArrowLeft className="w-4 h-4" /> Back to Sales
        </Link>
        <Button onClick={() => window.print()}>
          <Printer className="w-4 h-4" /> Print Receipt
        </Button>
      </div>

      <Card className="p-6 sm:p-8 print:shadow-none print:border-0">
        <div className="text-center border-b border-dashed border-slate-300 pb-4">
          <h1 className="text-xl font-bold text-slate-900">{shop.name}</h1>
          {shop.address && <p className="text-xs text-slate-500 mt-0.5">{shop.address}</p>}
          {shop.phone && <p className="text-xs text-slate-500">Ph: {shop.phone}</p>}
        </div>

        <div className="py-4 text-xs text-slate-600 flex justify-between border-b border-dashed border-slate-300">
          <div>
            <p className="font-semibold text-slate-900">{sale.invoice_no}</p>
            <p>{formatDateTime(sale.created_at)}</p>
          </div>
          <div className="text-right">
            <p className="font-semibold text-slate-900">{customer?.name || "Walk-in Customer"}</p>
            {customer?.phone && <p>{customer.phone}</p>}
          </div>
        </div>

        <table className="w-full text-xs my-4">
          <thead>
            <tr className="border-b border-slate-200 text-slate-500">
              <th className="py-1.5 text-left">Item</th>
              <th className="py-1.5 text-right">Qty</th>
              <th className="py-1.5 text-right">Rate</th>
              <th className="py-1.5 text-right">Amount</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {sale.items.map((it) => (
              <tr key={it.id}>
                <td className="py-2 font-medium text-slate-900">{it.item_name}</td>
                <td className="py-2 text-right">
                  {it.quantity} {it.unit || ""}
                </td>
                <td className="py-2 text-right">{formatINR(it.unit_price)}</td>
                <td className="py-2 text-right font-semibold">{formatINR(it.line_total)}</td>
              </tr>
            ))}
          </tbody>
        </table>

        <div className="border-t border-dashed border-slate-300 pt-3 space-y-1.5 text-sm">
          {sale.discount && Number(sale.discount) > 0 && (
            <>
              <div className="flex justify-between text-slate-600 text-xs">
                <span>Subtotal</span>
                <span>{formatINR(sale.subtotal || sale.total)}</span>
              </div>
              <div className="flex justify-between text-emerald-700 text-xs">
                <span>Discount</span>
                <span>-{formatINR(sale.discount)}</span>
              </div>
            </>
          )}
          <div className="flex justify-between font-bold text-slate-900 text-base">
            <span>Total</span>
            <span>{formatINR(sale.total)}</span>
          </div>
          <div className="flex justify-between text-emerald-700">
            <span>Paid ({sale.payment_method.toUpperCase()})</span>
            <span>{formatINR(sale.amount_paid)}</span>
          </div>
          <div className="flex justify-between text-amber-700 font-medium">
            <span>Due on this bill</span>
            <span>{formatINR(sale.due)}</span>
          </div>
          {customer && (
            <div className="flex justify-between text-xs text-slate-600 pt-2 border-t border-slate-100">
              <span>Total Customer Outstanding</span>
              <span className="font-semibold text-slate-900">{formatINR(customer.outstanding)}</span>
            </div>
          )}
        </div>

        <p className="text-center text-[11px] text-slate-400 mt-6">Thank you for shopping with us! · Powered by DukaanOS</p>
      </Card>
    </div>
  );
}
