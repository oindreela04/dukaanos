import React from "react";
import { motion } from "framer-motion";
import { Loader2, X } from "lucide-react";

export function Card({
  children,
  className = "",
  hover = false,
}: {
  children: React.ReactNode;
  className?: string;
  hover?: boolean;
}) {
  return (
    <div
      className={`desi-card ${hover ? "desi-card-hover" : ""} ${className}`}
    >
      {children}
    </div>
  );
}

export function Button({
  children,
  variant = "primary",
  size = "md",
  loading = false,
  className = "",
  ...rest
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "sm" | "md" | "lg";
  loading?: boolean;
}) {
  const variants = {
    primary: "bg-[#00C48C] text-[#14121F] hover:bg-[#00D69A] font-bold desi-press",
    secondary: "bg-[#14121F] text-[#FFF9ED] hover:bg-[#232036] font-bold desi-press",
    ghost: "bg-[#FFFDF7] text-[#14121F] hover:bg-[#FFF2D6] font-semibold desi-press",
    danger: "bg-[#FF2E93] text-white hover:bg-[#F01880] font-bold desi-press",
  };
  const sizes = {
    sm: "px-3.5 py-1.5 text-xs rounded-xl",
    md: "px-4 py-2.5 text-sm rounded-2xl",
    lg: "px-5 py-3 text-base rounded-2xl",
  };
  return (
    <button
      disabled={loading || rest.disabled}
      className={`inline-flex items-center justify-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer ${variants[variant]} ${sizes[size]} ${className}`}
      {...rest}
    >
      {loading && <Loader2 className="w-4 h-4 animate-spin" />}
      {children}
    </button>
  );
}

export function Badge({
  children,
  tone = "slate",
}: {
  children: React.ReactNode;
  tone?: "emerald" | "amber" | "rose" | "slate" | "teal";
}) {
  const styles = {
    emerald: "bg-[#D1FAE5] text-[#065F46] border-[#14121F]",
    teal: "bg-[#CCFBF1] text-[#115E59] border-[#14121F]",
    amber: "bg-[#FEF3C7] text-[#92400E] border-[#14121F]",
    rose: "bg-[#FFE4E6] text-[#9F1239] border-[#14121F]",
    slate: "bg-[#F1F5F9] text-[#1E293B] border-[#14121F]",
  };
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-bold border-[1.5px] shadow-[1.5px_1.5px_0_#14121F] ${styles[tone]}`}
    >
      {children}
    </span>
  );
}

export function Modal({
  open,
  onClose,
  title,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: React.ReactNode;
}) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-[#14121F]/60 backdrop-blur-xs p-0 sm:p-4">
      <motion.div
        initial={{ opacity: 0, y: 24, scale: 0.96 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        exit={{ opacity: 0, y: 12 }}
        className="w-full sm:max-w-lg max-h-[90vh] overflow-y-auto rounded-t-3xl sm:rounded-3xl bg-[#FFFDF8] border-2 border-[#14121F] shadow-[8px_8px_0_#14121F]"
      >
        <div className="h-1.5 w-full toran-bar" />
        <div className="sticky top-0 z-10 flex items-center justify-between px-5 py-4 border-b-2 border-[#14121F]/10 bg-[#FFFDF8]/95 backdrop-blur">
          <h3 className="font-display text-lg font-extrabold text-[#14121F]">{title}</h3>
          <button
            onClick={onClose}
            className="p-1.5 rounded-xl bg-[#FFF2D6] border-2 border-[#14121F] text-[#14121F] hover:bg-[#FFB703] cursor-pointer transition"
            aria-label="Close"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="p-5">{children}</div>
      </motion.div>
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  subtitle,
  action,
}: {
  icon: React.ReactNode;
  title: string;
  subtitle: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-10 px-4">
      <div className="w-14 h-14 rounded-2xl bg-[#FFB703]/30 border-2 border-[#14121F] shadow-[3px_3px_0_#14121F] text-[#14121F] flex items-center justify-center mb-3 -rotate-3">
        {icon}
      </div>
      <p className="font-display text-base font-extrabold text-[#14121F]">{title}</p>
      <p className="text-xs text-[#5B5870] mt-1 max-w-xs font-medium">{subtitle}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  right,
}: {
  title: string;
  subtitle?: string;
  right?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-6">
      <div>
        <h1 className="font-display text-2xl sm:text-3xl font-extrabold tracking-tight text-[#14121F]">{title}</h1>
        {subtitle && <p className="text-sm font-medium text-[#5B5870] mt-0.5">{subtitle}</p>}
      </div>
      {right && <div className="flex items-center gap-2.5 flex-wrap">{right}</div>}
    </div>
  );
}

export const inputCls =
  "w-full rounded-2xl border-2 border-[#14121F]/80 bg-[#FFFDF9] px-3.5 py-2.5 text-sm font-medium text-[#14121F] placeholder:text-[#8E8AA3] focus:border-[#FF5D22] focus:bg-white focus:outline-none focus:shadow-[3px_3px_0_#FF5D22] transition-all";

export const labelCls = "block text-xs font-bold text-[#14121F] mb-1.5 tracking-wide";
