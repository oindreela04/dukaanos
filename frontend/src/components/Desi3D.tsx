import React, { useRef, useState } from "react";
import { motion, useMotionValue, useScroll, useSpring, useTransform } from "framer-motion";
import { Loader2, Mic, Square } from "lucide-react";

/**
 * Thin saffron-to-emerald scroll progress bar pinned to the top of the viewport.
 */
export function ScrollProgressBar() {
  const { scrollYProgress } = useScroll();
  const scaleX = useSpring(scrollYProgress, { stiffness: 160, damping: 28, restDelta: 0.001 });
  return (
    <motion.div
      style={{ scaleX, transformOrigin: "0% 50%" }}
      className="fixed top-0 left-0 right-0 h-[3px] z-50 toran-bar pointer-events-none no-print"
    />
  );
}

/**
 * Interactive 3D perspective tilt card with dynamic cursor-tracking specular sheen.
 */
export function Tilt3DCard({
  children,
  className = "",
  maxTilt = 8,
}: {
  children: React.ReactNode;
  className?: string;
  maxTilt?: number;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const mx = useMotionValue(0.5);
  const my = useMotionValue(0.5);

  const rotateX = useSpring(useTransform(my, [0, 1], [maxTilt, -maxTilt]), { stiffness: 260, damping: 22 });
  const rotateY = useSpring(useTransform(mx, [0, 1], [-maxTilt, maxTilt]), { stiffness: 260, damping: 22 });
  const [glare, setGlare] = useState({ x: 50, y: 50, on: false });

  const onMove = (e: React.MouseEvent<HTMLDivElement>) => {
    const el = ref.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    const px = (e.clientX - r.left) / r.width;
    const py = (e.clientY - r.top) / r.height;
    mx.set(px);
    my.set(py);
    setGlare({ x: px * 100, y: py * 100, on: true });
  };

  const onLeave = () => {
    mx.set(0.5);
    my.set(0.5);
    setGlare((g) => ({ ...g, on: false }));
  };

  return (
    <div className="perspective-1000 h-full">
      <motion.div
        ref={ref}
        onMouseMove={onMove}
        onMouseLeave={onLeave}
        style={{ rotateX, rotateY, transformStyle: "preserve-3d" }}
        whileHover={{ z: 12 }}
        className={`relative rounded-2xl bg-white border border-amber-200/70 shadow-[0_6px_22px_-6px_rgba(11,19,43,0.09)] hover:shadow-[0_18px_36px_-10px_rgba(234,88,12,0.18)] transition-shadow duration-300 overflow-hidden h-full ${className}`}
      >
        {/* Dynamic specular glare */}
        <div
          className="pointer-events-none absolute inset-0 transition-opacity duration-300 z-10"
          style={{
            opacity: glare.on ? 0.55 : 0,
            background: `radial-gradient(circle at ${glare.x}% ${glare.y}%, rgba(254, 243, 199, 0.55), transparent 62%)`,
          }}
        />
        <div className="relative z-0 h-full">{children}</div>
      </motion.div>
    </div>
  );
}

/**
 * Scroll-triggered 3D entrance reveal.
 */
export function ScrollReveal({
  children,
  delay = 0,
  className = "",
}: {
  children: React.ReactNode;
  delay?: number;
  className?: string;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 24, scale: 0.98 }}
      whileInView={{ opacity: 1, y: 0, scale: 1 }}
      viewport={{ once: true, amount: 0.12 }}
      transition={{ duration: 0.45, delay, ease: [0.22, 1, 0.36, 1] }}
      className={className}
    >
      {children}
    </motion.div>
  );
}

/**
 * Decorative Indian Rangoli / Mandala SVG ornament for hero cards and banners.
 */
export function RangoliOrnament({ className = "w-56 h-56 opacity-15" }: { className?: string }) {
  const petals = Array.from({ length: 12 }, (_, i) => i * 30);
  return (
    <svg viewBox="0 0 200 200" fill="none" className={`pointer-events-none select-none ${className}`} aria-hidden="true">
      <circle cx="100" cy="100" r="88" stroke="currentColor" strokeWidth="1" strokeDasharray="4 4" />
      <circle cx="100" cy="100" r="66" stroke="currentColor" strokeWidth="1.2" />
      <circle cx="100" cy="100" r="38" stroke="currentColor" strokeWidth="1" />
      {petals.map((deg) => (
        <g key={deg} transform={`rotate(${deg} 100 100)`}>
          <path
            d="M100 16 C112 36, 112 58, 100 72 C88 58, 88 36, 100 16 Z"
            stroke="currentColor"
            strokeWidth="1.2"
            fill="currentColor"
            fillOpacity="0.12"
          />
          <circle cx="100" cy="10" r="2.2" fill="currentColor" />
        </g>
      ))}
    </svg>
  );
}

/**
 * Interactive 3D Audio-Reactive Desi Mandala Voice Orb.
 */
export function VoiceOrb3D({
  recording = false,
  processing = false,
  level = 0,
  size = "lg",
  onClick,
}: {
  recording?: boolean;
  processing?: boolean;
  level?: number;
  size?: "sm" | "lg";
  onClick?: () => void;
}) {
  const isLg = size === "lg";
  const boxCls = isLg ? "w-44 h-44" : "w-24 h-24";
  const btnCls = isLg ? "w-28 h-28" : "w-16 h-16";
  const iconCls = isLg ? "w-11 h-11" : "w-7 h-7";
  const scalePulse = recording ? 1 + Math.min(0.28, level / 220) : 1;

  return (
    <div className={`relative flex items-center justify-center ${boxCls} perspective-1000 select-none`}>
      {/* Outer rotating Rangoli halo */}
      <motion.div
        animate={{ scale: recording ? [1, 1.12 + level / 250, 1] : [1, 1.04, 1] }}
        transition={{ repeat: Infinity, duration: recording ? 0.9 : 3.6 }}
        className={`absolute inset-0 flex items-center justify-center ${
          recording ? "text-orange-500" : "text-amber-500"
        }`}
      >
        <RangoliOrnament className={`${boxCls} ${recording ? "opacity-55" : "opacity-30"} animate-slow-spin`} />
      </motion.div>

      {/* 3D tilted orbital ring 1 */}
      <div
        className="absolute inset-3 rounded-full border-2 border-dashed border-emerald-400/50 animate-reverse-spin pointer-events-none"
        style={{ transform: "rotateX(62deg) rotateY(18deg)" }}
      />

      {/* 3D tilted orbital ring 2 */}
      <div
        className={`absolute inset-4 rounded-full border-2 pointer-events-none transition-colors duration-300 ${
          recording ? "border-orange-500/70" : "border-amber-400/55"
        }`}
        style={{
          transform: `rotateX(58deg) rotateY(-24deg) scale(${scalePulse})`,
        }}
      />

      {/* Audio-reactive glowing aura */}
      <motion.div
        animate={{
          scale: recording ? 1.15 + level / 140 : [0.95, 1.08, 0.95],
          opacity: recording ? 0.55 : 0.3,
        }}
        transition={recording ? { duration: 0.1 } : { repeat: Infinity, duration: 3 }}
        className={`absolute ${btnCls} rounded-full blur-2xl pointer-events-none ${
          recording
            ? "bg-gradient-to-tr from-rose-500 via-orange-500 to-amber-400"
            : "bg-gradient-to-tr from-emerald-500 via-teal-400 to-amber-400"
        }`}
      />

      {/* Core 3D glossy tactile sphere button */}
      <motion.button
        type="button"
        disabled={processing}
        onClick={onClick}
        whileHover={{ scale: 1.07 }}
        whileTap={{ scale: 0.93 }}
        animate={{ scale: scalePulse }}
        className={`relative z-10 ${btnCls} rounded-full flex items-center justify-center text-white cursor-pointer disabled:opacity-70 shadow-[0_14px_34px_-6px_rgba(5,150,105,0.55),inset_0_3px_8px_rgba(255,255,255,0.45)] border-2 border-white/40 transition-colors ${
          recording
            ? "bg-gradient-to-br from-rose-500 via-orange-600 to-amber-500 shadow-[0_14px_36px_-4px_rgba(234,88,12,0.65)]"
            : "bg-gradient-to-br from-emerald-500 via-teal-600 to-emerald-800"
        }`}
        aria-label={recording ? "Stop recording" : "Start voice command"}
      >
        {/* Specular sphere highlight */}
        <span className="pointer-events-none absolute top-2 left-3.5 w-1/3 h-1/4 rounded-full bg-white/35 blur-[2px] -rotate-12" />
        {processing ? (
          <Loader2 className={`${iconCls} animate-spin`} />
        ) : recording ? (
          <Square className={`${isLg ? "w-8 h-8" : "w-5 h-5"} fill-white`} />
        ) : (
          <Mic className={iconCls} />
        )}
      </motion.button>
    </div>
  );
}

/**
 * Dynamic time-of-day trilingual Indian greeting.
 */
export function getDesiGreeting(): { bn: string; hi: string; en: string } {
  const hr = new Date().getHours();
  if (hr < 12) return { bn: "শুভ সকাল", hi: "सुप्रभात", en: "Good Morning" };
  if (hr < 17) return { bn: "নমস্কার", hi: "नमस्ते", en: "Namaste" };
  return { bn: "শুভ সন্ধ্যা", hi: "शुभ संध्या", en: "Good Evening" };
}
