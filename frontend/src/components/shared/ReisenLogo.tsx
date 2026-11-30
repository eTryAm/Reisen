"use client";

import React from "react";
import { cn } from "@/lib/utils";

interface ReisenLogoProps {
  brandName?: string;
  size?: "sm" | "md" | "lg";
  badge?: string;
  darkSurface?: boolean;
  className?: string;
}

const SIZE_CLASSES: Record<
  NonNullable<ReisenLogoProps["size"]>,
  { pill: string; text: string; swooshWidth: string; badge: string }
> = {
  sm: {
    pill: "px-3.5 py-1 shadow-[0_2px_0_0_#c2410c,0_4px_10px_-2px_rgba(249,115,22,0.35)]",
    text: "text-[17px] leading-none",
    swooshWidth: "w-10",
    badge: "px-2 py-0.5 text-[10px]",
  },
  md: {
    pill: "px-4 py-1.5 shadow-[0_3px_0_0_#c2410c,0_6px_14px_-3px_rgba(249,115,22,0.4)]",
    text: "text-xl leading-none",
    swooshWidth: "w-12",
    badge: "px-2 py-0.5 text-[10px]",
  },
  lg: {
    pill: "px-6 py-2 shadow-[0_3px_0_0_#c2410c,0_8px_18px_-3px_rgba(249,115,22,0.45)]",
    text: "text-2xl leading-none",
    swooshWidth: "w-16",
    badge: "px-2.5 py-0.5 text-xs",
  },
};

export function ReisenLogo({
  brandName,
  size = "md",
  badge,
  darkSurface = false,
  className,
}: ReisenLogoProps) {
  const s = SIZE_CLASSES[size];
  const raw = (brandName || "reisen").trim() || "reisen";
  const label = raw.toLowerCase() === "reisen" ? "reisen" : raw;

  return (
    <span className={cn("inline-flex items-center gap-2 select-none", className)}>
      <span
        className={cn(
          "relative inline-flex flex-col items-center justify-center rounded-full bg-brand-500 bg-gradient-to-b from-[#ff8426] via-[#f97316] to-[#ea580c] ring-1 ring-inset ring-white/30 transition-transform duration-150",
          s.pill
        )}
      >
        <span
          className={cn(
            "font-black tracking-[-0.04em] text-white [text-shadow:0_1px_1px_rgba(124,45,18,0.5)]",
            s.text
          )}
        >
          {label}
        </span>
        <svg
          aria-hidden="true"
          viewBox="0 0 64 6"
          fill="none"
          className={cn("mt-0.5 h-1 opacity-90", s.swooshWidth)}
        >
          <path
            d="M2 4.2C20 1.2 44 1.2 62 3.5"
            stroke="#FFFFFF"
            strokeWidth="2.2"
            strokeLinecap="round"
          />
        </svg>
      </span>
      {badge && (
        <span
          className={cn(
            "rounded-full font-bold uppercase tracking-wide",
            s.badge,
            darkSurface
              ? "bg-brand-500/20 text-brand-400 ring-1 ring-brand-500/30"
              : "bg-brand-100 text-brand-700"
          )}
        >
          {badge}
        </span>
      )}
    </span>
  );
}
