import React from "react";
import { motion } from "framer-motion";

interface LogoProps {
  size?: "sm" | "md" | "lg";
  showWordmark?: boolean;
  dark?: boolean;
  subtitle?: string;
}

/**
 * Playful Desi Gen-Z Brand Logo for DukaanOS:
 * Striped Kirana canopy awning + Haldi-Gold badge + Mint Rupee-Voicewave emblem + chunky sticker wordmark.
 */
export function DukaanOSLogo({
  size = "md",
  showWordmark = true,
  dark = false,
  subtitle,
}: LogoProps) {
  const iconSizes = {
    sm: "w-9 h-9",
    md: "w-11 h-11",
    lg: "w-14 h-14",
  };
  const titleSizes = {
    sm: "text-lg",
    md: "text-xl",
    lg: "text-3xl",
  };

  return (
    <div className="inline-flex items-center gap-3 select-none group">
      <motion.div
        whileHover={{ rotate: [-2, 4, -2, 0], scale: 1.06 }}
        transition={{ duration: 0.45 }}
        className={`relative shrink-0 ${iconSizes[size]}`}
      >
        <svg viewBox="0 0 64 64" fill="none" className="w-full h-full drop-shadow-sm" aria-label="DukaanOS Logo">
          {/* Tactile Neo-Desi offset shadow */}
          <rect x="7" y="9" width="52" height="50" rx="16" fill="#14121F" />
          {/* Haldi Gold Body */}
          <rect x="4" y="6" width="52" height="50" rx="16" fill="#FFB703" stroke="#14121F" strokeWidth="3.2" />
          {/* Striped Kirana Awning Canopy */}
          <path
            d="M4 21C4 12.716 10.716 6 19 6H41C49.284 6 56 12.716 56 21V22.5H4V21Z"
            fill="#FF5D22"
            stroke="#14121F"
            strokeWidth="3.2"
          />
          <rect x="16" y="7.5" width="8" height="14" fill="#FFF9ED" />
          <rect x="36" y="7.5" width="8" height="14" fill="#FFF9ED" />
          {/* Scalloped Canopy Trim */}
          <path
            d="M5 22C7.5 26 12 26 14.5 22C17 26 22.5 26 25 22C27.5 26 33 26 35.5 22C38 26 43.5 26 46 22C48.5 26 53.5 26 55.5 22"
            fill="#FF5D22"
            stroke="#14121F"
            strokeWidth="2.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          {/* Mint Pudina Shop Counter Window */}
          <rect x="12" y="29" width="36" height="21" rx="8" fill="#00C48C" stroke="#14121F" strokeWidth="2.8" />
          {/* Playful Rupee ₹ Mark */}
          <path
            d="M20.5 34.5H31.5M20.5 38.5H31.5M23.5 34.5C26.8 34.5 28.5 36.2 28.5 38.5C28.5 40.8 26.6 42.1 23 42.1L29 46.5"
            stroke="#14121F"
            strokeWidth="2.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          {/* Voice Soundwaves */}
          <path d="M36.5 36.2C38.4 38 38.4 41.2 36.5 43" stroke="#FFF9ED" strokeWidth="2.6" strokeLinecap="round" />
          <path d="M40.5 33.8C43.4 36.8 43.4 42.4 40.5 45.4" stroke="#FFF9ED" strokeWidth="2.6" strokeLinecap="round" />
          {/* Tiny Rani Pink Sparkle Star */}
          <circle cx="52" cy="11" r="4.5" fill="#FF2E93" stroke="#14121F" strokeWidth="2" />
        </svg>
      </motion.div>

      {showWordmark && (
        <div className="min-w-0 leading-none">
          <div className="flex items-center gap-1.5">
            <span
              className={`font-display font-extrabold tracking-tight ${titleSizes[size]} ${
                dark ? "text-white" : "text-[#14121F]"
              }`}
            >
              Dukaan
            </span>
            <span className="font-display font-black text-xs sm:text-sm px-2 py-0.5 rounded-lg bg-[#FFB703] text-[#14121F] border-2 border-[#14121F] shadow-[2px_2px_0_#14121F] -rotate-3 inline-block group-hover:rotate-3 transition-transform">
              OS
            </span>
          </div>
          {subtitle && (
            <p className={`text-[11px] font-semibold mt-1 truncate ${dark ? "text-[#7BF1A8]" : "text-[#5B5870]"}`}>
              {subtitle}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
