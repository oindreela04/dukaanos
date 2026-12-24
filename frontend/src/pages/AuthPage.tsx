import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { Mic, ShieldCheck, Store, TrendingUp } from "lucide-react";
import { api } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { Button, inputCls, labelCls } from "../components/UI";
import type { Lang } from "../types";

export default function AuthPage() {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [shopName, setShopName] = useState("");
  const [ownerName, setOwnerName] = useState("");
  const [phone, setPhone] = useState("");
  const [lang, setLang] = useState<Lang>("bn-IN");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const { setSession } = useAuth();
  const navigate = useNavigate();

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res =
        mode === "login"
          ? await api.login(email, password)
          : await api.register({
              shop_name: shopName,
              owner_name: ownerName,
              email,
              password,
              phone: phone || undefined,
              preferred_language: lang,
            });
      setSession(res.token, res.user, res.shop);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen grid lg:grid-cols-2 bg-[#FAF8F3]">
      {/* Left Brand Panel */}
      <div className="hidden lg:flex flex-col justify-between bg-[#0F172A] text-white p-12 relative overflow-hidden">
        <div className="absolute -right-24 -top-24 w-96 h-96 rounded-full bg-emerald-500/15 blur-3xl pointer-events-none" />
        <div className="absolute -left-24 -bottom-24 w-96 h-96 rounded-full bg-teal-500/10 blur-3xl pointer-events-none" />

        <div className="flex items-center gap-3 relative z-10">
          <div className="w-11 h-11 rounded-2xl bg-gradient-to-br from-emerald-400 to-teal-600 flex items-center justify-center shadow-lg shadow-emerald-500/30">
            <Store className="w-6 h-6 text-white" />
          </div>
          <div>
            <p className="text-xl font-bold tracking-tight">DukaanOS</p>
            <p className="text-xs text-emerald-300">Powered by Sarvam AI</p>
          </div>
        </div>

        <div className="relative z-10 max-w-md space-y-6">
          <h1 className="text-4xl font-extrabold tracking-tight leading-tight">
            Your entire shop.
            <br />
            <span className="text-emerald-400">One conversation away.</span>
          </h1>
          <p className="text-slate-300 text-base leading-relaxed">
            Record sales, track customer udhaar, manage inventory, and inspect daily profits just by speaking naturally
            in <strong className="text-white">বাংলা</strong>, <strong className="text-white">हिन्दी</strong>, or{" "}
            <strong className="text-white">English</strong>.
          </p>

          <div className="space-y-3 pt-2">
            {[
              { icon: Mic, text: "Voice-first billing & udhaar with Sarvam Saaras + Bulbul" },
              { icon: TrendingUp, text: "Real-time revenue, cash received & estimated gross profit" },
              { icon: ShieldCheck, text: "Exact decimal accounting with isolated shop data" },
            ].map((f, i) => (
              <div key={i} className="flex items-center gap-3 text-sm text-slate-200">
                <div className="w-8 h-8 rounded-lg bg-emerald-500/15 text-emerald-300 flex items-center justify-center shrink-0">
                  <f.icon className="w-4 h-4" />
                </div>
                <span>{f.text}</span>
              </div>
            ))}
          </div>
        </div>

        <p className="text-xs text-slate-500 relative z-10">
          Built for India&apos;s kirana stores &amp; small retailers.
        </p>
      </div>

      {/* Right Auth Form */}
      <div className="flex items-center justify-center p-6 sm:p-10">
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          className="w-full max-w-md bg-white rounded-3xl border border-slate-200/80 shadow-xl shadow-slate-900/5 p-7 sm:p-9"
        >
          <div className="flex lg:hidden items-center gap-2.5 mb-6">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-emerald-500 to-teal-600 flex items-center justify-center text-white">
              <Store className="w-5 h-5" />
            </div>
            <div>
              <p className="font-bold text-slate-900 leading-tight">DukaanOS</p>
              <p className="text-[11px] text-emerald-700">Your entire shop. One conversation away.</p>
            </div>
          </div>

          <div className="flex rounded-xl bg-slate-100 p-1 mb-6">
            {(["login", "register"] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => {
                  setMode(m);
                  setError(null);
                }}
                className={`flex-1 py-2 text-sm font-semibold rounded-lg transition cursor-pointer ${
                  mode === m ? "bg-white text-slate-900 shadow-xs" : "text-slate-500 hover:text-slate-800"
                }`}
              >
                {m === "login" ? "Sign in" : "Create Shop"}
              </button>
            ))}
          </div>

          {error && (
            <div className="mb-4 rounded-xl bg-rose-50 border border-rose-200 px-3.5 py-2.5 text-xs text-rose-700">
              {error}
            </div>
          )}

          <form onSubmit={submit} className="space-y-4">
            {mode === "register" && (
              <>
                <div>
                  <label className={labelCls}>Shop Name *</label>
                  <input
                    className={inputCls}
                    required
                    placeholder="e.g. Maa Tara Kirana Store"
                    value={shopName}
                    onChange={(e) => setShopName(e.target.value)}
                  />
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className={labelCls}>Owner Name *</label>
                    <input
                      className={inputCls}
                      required
                      placeholder="e.g. Subhajit Das"
                      value={ownerName}
                      onChange={(e) => setOwnerName(e.target.value)}
                    />
                  </div>
                  <div>
                    <label className={labelCls}>Phone</label>
                    <input
                      className={inputCls}
                      placeholder="98XXXXXXXX"
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                    />
                  </div>
                </div>
                <div>
                  <label className={labelCls}>Preferred Voice Language</label>
                  <select className={inputCls} value={lang} onChange={(e) => setLang(e.target.value as Lang)}>
                    <option value="bn-IN">বাংলা (Bengali)</option>
                    <option value="hi-IN">हिन्दी (Hindi)</option>
                    <option value="en-IN">English (India)</option>
                  </select>
                </div>
              </>
            )}

            <div>
              <label className={labelCls}>Email *</label>
              <input
                type="email"
                className={inputCls}
                required
                placeholder="shop@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>

            <div>
              <label className={labelCls}>Password *</label>
              <input
                type="password"
                className={inputCls}
                required
                minLength={mode === "register" ? 8 : 1}
                placeholder={mode === "register" ? "Minimum 8 characters" : "Enter password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>

            <Button type="submit" loading={loading} className="w-full mt-2" size="lg">
              {mode === "login" ? "Sign in to DukaanOS" : "Launch My Shop"}
            </Button>
          </form>
        </motion.div>
      </div>
    </div>
  );
}
