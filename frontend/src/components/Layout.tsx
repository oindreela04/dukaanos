import React, { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import Lenis from "lenis";
import { motion } from "framer-motion";
import {
  BarChart3,
  BookOpen,
  LayoutDashboard,
  LogOut,
  Menu,
  Mic,
  Package,
  Receipt,
  Settings,
  Sparkles,
  Wallet,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { ScrollProgressBar } from "./Desi3D";
import { DukaanOSLogo } from "./DukaanOSLogo";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", emoji: "🏠", icon: LayoutDashboard, end: true },
  { to: "/voice", label: "Voice AI", emoji: "🎙️", icon: Mic, highlight: true },
  { to: "/sales", label: "Sales & Bills", emoji: "🧾", icon: Receipt },
  { to: "/ledger", label: "Udhaar Khata", emoji: "📒", icon: BookOpen },
  { to: "/inventory", label: "Stock Room", emoji: "📦", icon: Package },
  { to: "/expenses", label: "Kharcha", emoji: "💸", icon: Wallet },
  { to: "/reports", label: "Analytics", emoji: "📈", icon: BarChart3 },
  { to: "/settings", label: "Settings", emoji: "⚙️", icon: Settings },
];

export default function Layout() {
  const { shop, user, logout } = useAuth();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced) return;
    const lenis = new Lenis({ duration: 1.05, easing: (t) => Math.min(1, 1.001 - Math.pow(2, -10 * t)) });
    let rafId = 0;
    const raf = (time: number) => {
      lenis.raf(time);
      rafId = requestAnimationFrame(raf);
    };
    rafId = requestAnimationFrame(raf);
    return () => {
      cancelAnimationFrame(rafId);
      lenis.destroy();
    };
  }, []);

  useEffect(() => {
    setDrawerOpen(false);
    window.scrollTo({ top: 0 });
  }, [location.pathname]);

  return (
    <div className="min-h-screen flex desi-canvas text-[#14121F]">
      <ScrollProgressBar />

      {/* Desktop Sidebar — Kajal Indigo with Festive Toran & Playful Desi Nav */}
      <aside className="hidden lg:flex lg:flex-col lg:w-68 lg:fixed lg:inset-y-0 bg-[#14121F] text-[#FFF9ED] border-r-2 border-[#14121F] shadow-2xl no-print">
        <div className="h-2 w-full toran-bar" />
        <div className="px-5 py-5 border-b border-white/10">
          <DukaanOSLogo size="md" dark subtitle={shop?.name || "Your Kirana Shop"} />
        </div>

        <nav className="flex-1 px-3.5 py-4 space-y-1.5 overflow-y-auto">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3.5 py-2.5 rounded-2xl text-sm font-bold transition-all ${
                    isActive
                      ? "bg-[#FFB703] text-[#14121F] border-2 border-[#14121F] shadow-[3px_3px_0_#FF5D22] -translate-y-0.5"
                      : item.highlight
                      ? "text-[#7BF1A8] bg-[#00C48C]/15 border border-[#00C48C]/40 hover:bg-[#00C48C]/25"
                      : "text-slate-300 hover:bg-white/10 hover:text-white"
                  }`
                }
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{item.label}</span>
                {item.highlight ? (
                  <span className="ml-auto text-[10px] font-black uppercase tracking-wider px-2 py-0.5 rounded-full bg-[#FF2E93] text-white">
                    LIVE
                  </span>
                ) : (
                  <span className="ml-auto text-sm opacity-80">{item.emoji}</span>
                )}
              </NavLink>
            );
          })}
        </nav>

        {/* Sarvam 4-Model Status Badge */}
        <div className="mx-3.5 mb-3 p-3 rounded-2xl bg-gradient-to-br from-[#1F1B33] to-[#172826] border border-[#00C48C]/35">
          <div className="flex items-center gap-2 text-[11px] font-extrabold text-[#FFB703]">
            <Sparkles className="w-3.5 h-3.5" />
            <span>Sarvam 4-Model AI</span>
            <span className="ml-auto w-2 h-2 rounded-full bg-[#00C48C] animate-pulse" />
          </div>
          <p className="text-[10px] text-slate-300 mt-1 font-medium">
            Saaras · Prism · 105B · Bulbul
          </p>
        </div>

        <div className="p-4 border-t border-white/10">
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="text-xs font-extrabold text-white truncate">{user?.name}</p>
              <p className="text-[11px] text-slate-400 truncate">{user?.email}</p>
            </div>
            <button
              onClick={logout}
              title="Log out"
              className="p-2 rounded-xl bg-white/10 text-slate-200 hover:bg-[#FF2E93] hover:text-white cursor-pointer transition"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Mobile Top Bar */}
      <header className="lg:hidden fixed top-0 inset-x-0 z-30 h-16 bg-[#14121F] text-white px-4 flex items-center justify-between border-b-2 border-[#FFB703]/40 shadow-md no-print">
        <DukaanOSLogo size="sm" dark subtitle={shop?.name} />
        <button
          onClick={() => setDrawerOpen((v) => !v)}
          className="p-2 rounded-xl bg-white/10 text-white hover:bg-[#FFB703] hover:text-[#14121F] transition"
          aria-label="Menu"
        >
          {drawerOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
        </button>
      </header>

      {/* Mobile Slide-down Drawer */}
      {drawerOpen && (
        <div
          className="lg:hidden fixed inset-0 top-16 z-30 bg-[#14121F]/70 backdrop-blur-xs no-print"
          onClick={() => setDrawerOpen(false)}
        >
          <div
            className="bg-[#14121F] text-[#FFF9ED] p-4 space-y-1.5 border-b-2 border-[#FFB703]"
            onClick={(e) => e.stopPropagation()}
          >
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3.5 py-2.5 rounded-2xl text-sm font-bold ${
                      isActive ? "bg-[#FFB703] text-[#14121F]" : "text-slate-200 hover:bg-white/10"
                    }`
                  }
                >
                  <Icon className="w-4 h-4" />
                  <span>{item.label}</span>
                  <span className="ml-auto">{item.emoji}</span>
                </NavLink>
              );
            })}
            <button
              onClick={logout}
              className="w-full flex items-center gap-3 px-3.5 py-2.5 rounded-2xl text-sm font-bold text-[#FF6B9D] hover:bg-white/10"
            >
              <LogOut className="w-4 h-4" /> Log out
            </button>
          </div>
        </div>
      )}

      {/* Main Content */}
      <main className="flex-1 lg:pl-68 pt-18 lg:pt-0 pb-24 lg:pb-10 min-w-0">
        <motion.div
          key={location.pathname}
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
          className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-6"
        >
          <Outlet />
        </motion.div>
      </main>

      {/* Mobile Bottom Tab Bar with bold Desi Voice FAB */}
      <nav className="lg:hidden fixed bottom-0 inset-x-0 z-30 bg-[#FFFDF7]/95 backdrop-blur border-t-2 border-[#14121F] px-2 py-1.5 flex items-center justify-around no-print">
        <NavLink
          to="/"
          end
          className={({ isActive }) =>
            `flex flex-col items-center gap-0.5 px-3 py-1 text-[11px] font-bold ${
              isActive ? "text-[#FF5D22]" : "text-[#5B5870]"
            }`
          }
        >
          <LayoutDashboard className="w-5 h-5" />
          Home
        </NavLink>
        <NavLink
          to="/sales"
          className={({ isActive }) =>
            `flex flex-col items-center gap-0.5 px-3 py-1 text-[11px] font-bold ${
              isActive ? "text-[#FF5D22]" : "text-[#5B5870]"
            }`
          }
        >
          <Receipt className="w-5 h-5" />
          Bills
        </NavLink>
        <NavLink to="/voice" className="relative -mt-7 flex flex-col items-center" aria-label="Voice Assistant">
          <span className="w-15 h-15 rounded-2xl rotate-3 bg-gradient-to-br from-[#FF5D22] via-[#FFB703] to-[#00C48C] text-[#14121F] border-2 border-[#14121F] shadow-[3px_3px_0_#14121F] flex items-center justify-center">
            <Mic className="w-7 h-7 -rotate-3" />
          </span>
          <span className="text-[10px] font-extrabold text-[#14121F] mt-1">Bolo AI</span>
        </NavLink>
        <NavLink
          to="/ledger"
          className={({ isActive }) =>
            `flex flex-col items-center gap-0.5 px-3 py-1 text-[11px] font-bold ${
              isActive ? "text-[#FF5D22]" : "text-[#5B5870]"
            }`
          }
        >
          <BookOpen className="w-5 h-5" />
          Udhaar
        </NavLink>
        <NavLink
          to="/inventory"
          className={({ isActive }) =>
            `flex flex-col items-center gap-0.5 px-3 py-1 text-[11px] font-bold ${
              isActive ? "text-[#FF5D22]" : "text-[#5B5870]"
            }`
          }
        >
          <Package className="w-5 h-5" />
          Stock
        </NavLink>
      </nav>
    </div>
  );
}
