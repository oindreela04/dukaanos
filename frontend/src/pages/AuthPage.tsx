import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { Mic, ShieldCheck, Sparkles, TrendingUp, Zap } from "lucide-react";
import { api } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { Button, inputCls, labelCls } from "../components/UI";
import { RangoliOrnament, Tilt3DCard } from "../components/Desi3D";
import { DukaanOSLogo } from "../components/DukaanOSLogo";
import type { Lang } from "../types";

const VOICE_SAMPLES = [
  {
    lang: "বাংলা",
    quote: "আজ রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি। সে ২০০ টাকা দিয়েছে।",
    sale: "₹500",
    paid: "₹200",
    udhaar: "₹300",
  },
  {
    lang: "हिन्दी",
    quote: "राहुल को ५०० रुपये का सामान बेचा, उसने २०० रुपये दिए।",
    sale: "₹500",
    paid: "₹200",
    udhaar: "₹300",
  },
  {
    lang: "Hinglish",
    quote: "Rahul ko 500 ka rice aur oil diya, 200 UPI aa gaya, 300 udhaar.",
    sale: "₹500",
    paid: "₹200",
    udhaar: "₹300",
  },
];

export default function AuthPage() {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [sampleIdx, setSampleIdx] = useState(0);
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
  const sample = VOICE_SAMPLES[sampleIdx];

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
    <div className="min-h-screen grid lg:grid-cols-2 desi-canvas">
      {/* Left Brand Panel — Desi Gen-Z Pop Showcase */}
      <div className="hidden lg:flex flex-col justify-between bg-[#14121F] text-[#FFF9ED] p-12 relative overflow-hidden border-r-2 border-[#14121F]">
        <div className="absolute top-0 inset-x-0 h-2 toran-bar" />
        <div className="absolute -right-24 -top-24 text-[#FFB703]/20">
          <RangoliOrnament className="w-[420px] h-[420px] animate-slow-spin" />
        </div>
        <div className="absolute -left-24 -bottom-24 w-96 h-96 rounded-full bg-[#FF2E93]/15 blur-3xl pointer-events-none" />

        <div className="relative z-10 flex items-center justify-between gap-3">
          <DukaanOSLogo size="lg" dark subtitle="Powered by Sarvam AI · বাংলা · हिन्दी · English" />
          <span className="px-3 py-1 rounded-full bg-[#FF2E93] text-white text-xs font-extrabold border-2 border-[#14121F] shadow-[2px_2px_0_#FFB703] rotate-2">
            डिजिटल बही-खाता ⚡
          </span>
        </div>

        <div className="relative z-10 max-w-lg space-y-6">
          <div className="flex flex-wrap gap-2">
            <span className="px-3 py-1 rounded-full bg-[#FFB703] text-[#14121F] text-xs font-extrabold -rotate-1">
              🎙️ Bolo &amp; Bill
            </span>
            <span className="px-3 py-1 rounded-full bg-[#00C48C] text-[#14121F] text-xs font-extrabold rotate-1">
              💯 Pakka Hisaab
            </span>
            <span className="px-3 py-1 rounded-full bg-[#FF5D22] text-white text-xs font-extrabold -rotate-1">
              ⚡ 44ms Sarvam Prism
            </span>
          </div>

          <h1 className="font-display text-5xl font-extrabold tracking-tight leading-[1.06]">
            Your entire shop.
            <br />
            <span className="text-[#FFB703]">One conversation</span>{" "}
            <span className="text-[#00C48C]">away.</span>
          </h1>

          {/* Interactive 3D Floating Voice Bill Card with language switcher */}
          <Tilt3DCard maxTilt={9} className="!bg-[#1E1B2E] !border-[#FFB703] !shadow-[6px_6px_0_#FF5D22] p-5 text-white">
            <div className="flex items-center justify-between gap-2 mb-3">
              <span className="inline-flex items-center gap-1.5 text-xs font-extrabold text-[#FFB703]">
                <Sparkles className="w-3.5 h-3.5" /> Tap a language to preview
              </span>
              <div className="flex gap-1">
                {VOICE_SAMPLES.map((s, idx) => (
                  <button
                    key={s.lang}
                    type="button"
                    onClick={() => setSampleIdx(idx)}
                    className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold cursor-pointer transition ${
                      sampleIdx === idx
                        ? "bg-[#FFB703] text-[#14121F]"
                        : "bg-white/10 text-slate-300 hover:bg-white/20"
                    }`}
                  >
                    {s.lang}
                  </button>
                ))}
              </div>
            </div>
            <p className="text-base font-bold text-white leading-snug">
              &ldquo;{sample.quote}&rdquo;
            </p>
            <div className="mt-4 grid grid-cols-3 gap-2.5 text-center">
              <div className="rounded-2xl bg-white/10 py-2.5 border border-white/15">
                <p className="text-[10px] font-bold uppercase text-slate-300">Sale</p>
                <p className="font-display text-lg font-extrabold text-white">{sample.sale}</p>
              </div>
              <div className="rounded-2xl bg-[#00C48C]/20 py-2.5 border border-[#00C48C]/40">
                <p className="text-[10px] font-bold uppercase text-[#7BF1A8]">Cash In</p>
                <p className="font-display text-lg font-extrabold text-[#00C48C]">{sample.paid}</p>
              </div>
              <div className="rounded-2xl bg-[#FF5D22]/25 py-2.5 border border-[#FF5D22]/50">
                <p className="text-[10px] font-bold uppercase text-[#FFD166]">Udhaar</p>
                <p className="font-display text-lg font-extrabold text-[#FFB703]">{sample.udhaar}</p>
              </div>
            </div>
          </Tilt3DCard>

          <div className="grid grid-cols-1 gap-2.5 pt-1">
            {[
              { icon: Mic, color: "bg-[#FF5D22]", text: "Speak naturally in বাংলা, हिन्दी, or Hinglish (Saaras + Bulbul)" },
              { icon: Zap, color: "bg-[#FFB703] text-[#14121F]", text: "Sarvam Prism 44ms System-1 triage + Sarvam-105B ledger tools" },
              { icon: ShieldCheck, color: "bg-[#00C48C] text-[#14121F]", text: "Decimal-exact PostgreSQL accounting with shop isolation" },
            ].map((f, i) => (
              <div key={i} className="flex items-center gap-3 text-sm font-medium text-slate-200">
                <div className={`w-8 h-8 rounded-xl ${f.color} flex items-center justify-center shrink-0`}>
                  <f.icon className="w-4 h-4" />
                </div>
                <span>{f.text}</span>
              </div>
            ))}
          </div>
        </div>

        <p className="text-xs text-slate-400 relative z-10 font-medium">
          Made with ❤️ &amp; masala chai for India&apos;s kirana dukaan owners.
        </p>
      </div>

      {/* Right Auth Form */}
      <div className="flex items-center justify-center p-6 sm:p-10">
        <motion.div
          initial={{ opacity: 0, y: 18, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          className="w-full max-w-md desi-card p-7 sm:p-9 relative overflow-hidden"
        >
          <div className="absolute top-0 inset-x-0 h-1.5 toran-bar" />

          <div className="flex lg:hidden items-center justify-center mb-6">
            <DukaanOSLogo size="md" subtitle="Your entire shop. One conversation away." />
          </div>

          <div className="flex rounded-2xl bg-[#FFF2D6] border-2 border-[#14121F] p-1 mb-6">
            {(["login", "register"] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => {
                  setMode(m);
                  setError(null);
                }}
                className={`flex-1 py-2 text-sm font-extrabold rounded-xl transition cursor-pointer ${
                  mode === m
                    ? "bg-[#FFB703] text-[#14121F] border-2 border-[#14121F] shadow-[2px_2px_0_#14121F]"
                    : "text-[#5B5870] hover:text-[#14121F]"
                }`}
              >
                {m === "login" ? "🔑 Sign in" : "🚀 Create Shop"}
              </button>
            ))}
          </div>

          {error && (
            <div className="mb-4 rounded-2xl bg-[#FFE4E6] border-2 border-[#14121F] px-3.5 py-2.5 text-xs font-bold text-[#9F1239]">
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

            <Button type="submit" loading={loading} className="w-full mt-2 !bg-[#FFB703] hover:!bg-[#FFC533]" size="lg">
              {mode === "login" ? "Sign in to DukaanOS →" : "Launch My Dukaan 🚀"}
            </Button>
          </form>
        </motion.div>
      </div>
    </div>
  );
}
