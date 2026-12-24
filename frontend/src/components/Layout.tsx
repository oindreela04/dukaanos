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
  Store,
  Wallet,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { ScrollProgressBar } from "./Desi3D";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/voice", label: "Voice Assistant", icon: Mic, highlight: true },
  { to: "/sales", label: "Sales & Billing", icon: Receipt },
  { to: "/ledger", label: "Udhaar Ledger", icon: BookOpen },
  { to: "/inventory", label: "Inventory", icon: Package },
  { to: "/expenses", label: "Expenses", icon: Wallet },
  { to: "/reports", label: "Reports", icon: BarChart3 },
  { to: "/settings", label: "Settings", icon: Settings },
];

export default function Layout() {
  const { shop, user, logout } = useAuth();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const location = useLocation();

  // Smooth scrolling via Lenis (respects prefers-reduced-motion)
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
    <div className="min-h-screen flex desi-canvas text-[#0B132B]">
      <ScrollProgressBar />

      {/* Desktop Sidebar — Peacock Indigo with Saffron-Haldi-Emerald Toran Top Accent */}
      <aside className="hidden lg:flex lg:flex-col lg:w-64 lg:fixed lg:inset-y-0 bg-[#0B132B] text-slate-200 border-r border-amber-500/20 shadow-2xl no-print">
        <div className="h-1.5 w-full toran-bar" />
        <div className="px-5 py-5 flex items-center gap-3 border-b border-slate-800/80">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-orange-500 via-amber-500 to-emerald-500 flex items-center justify-center text-white shadow-lg shadow-orange-500/25">
            <Store className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <p className="font-bold text-white tracking-tight leading-tight flex items-center gap-1.5">
              DukaanOS
              <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-amber-400/20 text-amber-300">
                भारत
              </span>
            </p>
            <p className="text-[11px] text-emerald-300/90 truncate">{shop?.name || "Your Shop"}</p>
          </div>
        </div>

        <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-all ${
                    isActive
                      ? "bg-emerald-600 text-white shadow-sm shadow-emerald-600/30"
                      : item.highlight
                      ? "text-emerald-300 bg-emerald-500/10 hover:bg-emerald-500/20"
                      : "text-slate-300 hover:bg-slate-800/80 hover:text-white"
                  }`
                }
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{item.label}</span>
                {item.highlight && (
                  <span className="ml-auto text-[10px] uppercase tracking-wider px-1.5 py-0.5 rounded bg-emerald-400/20 text-emerald-200">
                    AI
                  </span>
                )}
              </NavLink>
            );
          })}
        </nav>

        <div className="p-4 border-t border-slate-800/80">
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="text-xs font-semibold text-white truncate">{user?.name}</p>
              <p className="text-[11px] text-slate-400 truncate">{user?.email}</p>
            </div>
            <button
              onClick={logout}
              title="Log out"
              className="p-2 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 cursor-pointer"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Mobile Top Bar */}
      <header className="lg:hidden fixed top-0 inset-x-0 z-30 h-14 bg-[#0F172A] text-white px-4 flex items-center justify-between shadow-sm no-print">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-emerald-400 to-teal-600 flex items-center justify-center">
            <Store className="w-4 h-4 text-white" />
          </div>
          <div className="min-w-0">
            <p className="text-sm font-bold leading-tight">DukaanOS</p>
            <p className="text-[11px] text-emerald-300 truncate">{shop?.name}</p>
          </div>
        </div>
        <button
          onClick={() => setDrawerOpen((v) => !v)}
          className="p-2 rounded-lg text-slate-200 hover:bg-slate-800"
          aria-label="Menu"
        >
          {drawerOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
        </button>
      </header>

      {/* Mobile Slide-down Drawer */}
      {drawerOpen && (
        <div className="lg:hidden fixed inset-0 top-14 z-30 bg-slate-950/60 no-print" onClick={() => setDrawerOpen(false)}>
          <div
            className="bg-[#0F172A] text-slate-200 p-4 space-y-1 border-b border-slate-800"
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
                    `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium ${
                      isActive ? "bg-emerald-600 text-white" : "text-slate-300 hover:bg-slate-800"
                    }`
                  }
                >
                  <Icon className="w-4 h-4" />
                  {item.label}
                </NavLink>
              );
            })}
            <button
              onClick={logout}
              className="w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium text-rose-300 hover:bg-slate-800"
            >
              <LogOut className="w-4 h-4" /> Log out
            </button>
          </div>
        </div>
      )}

      {/* Main Content */}
      <main className="flex-1 lg:pl-64 pt-16 lg:pt-0 pb-24 lg:pb-10 min-w-0">
        <motion.div
          key={location.pathname}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.22 }}
          className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-6"
        >
          <Outlet />
        </motion.div>
      </main>

      {/* Mobile Bottom Tab Bar with prominent center Voice button */}
      <nav className="lg:hidden fixed bottom-0 inset-x-0 z-30 bg-white/95 backdrop-blur border-t border-slate-200 px-2 py-1.5 flex items-center justify-around no-print">
        <NavLink
          to="/"
          end
          className={({ isActive }) =>
            `flex flex-col items-center gap-0.5 px-3 py-1 text-[11px] font-medium ${
              isActive ? "text-emerald-600" : "text-slate-500"
            }`
          }
        >
          <LayoutDashboard className="w-5 h-5" />
          Home
        </NavLink>
        <NavLink
          to="/sales"
          className={({ isActive }) =>
            `flex flex-col items-center gap-0.5 px-3 py-1 text-[11px] font-medium ${
              isActive ? "text-emerald-600" : "text-slate-500"
            }`
          }
        >
          <Receipt className="w-5 h-5" />
          Sales
        </NavLink>
        <NavLink
          to="/voice"
          className="relative -mt-6 flex flex-col items-center"
          aria-label="Voice Assistant"
        >
          <span className="w-14 h-14 rounded-full bg-gradient-to-br from-emerald-500 to-teal-600 text-white shadow-lg shadow-emerald-600/35 flex items-center justify-center ring-4 ring-[#FAF8F3]">
            <Mic className="w-6 h-6" />
          </span>
          <span className="text-[10px] font-semibold text-emerald-700 mt-0.5">Voice</span>
        </NavLink>
        <NavLink
          to="/ledger"
          className={({ isActive }) =>
            `flex flex-col items-center gap-0.5 px-3 py-1 text-[11px] font-medium ${
              isActive ? "text-emerald-600" : "text-slate-500"
            }`
          }
        >
          <BookOpen className="w-5 h-5" />
          Udhaar
        </NavLink>
        <NavLink
          to="/inventory"
          className={({ isActive }) =>
            `flex flex-col items-center gap-0.5 px-3 py-1 text-[11px] font-medium ${
              isActive ? "text-emerald-600" : "text-slate-500"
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
