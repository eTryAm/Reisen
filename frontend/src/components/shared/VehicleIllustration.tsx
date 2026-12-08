"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

interface VehicleIllustrationProps {
  iconKey?: string | null;
  className?: string;
}

export function VehicleIllustration({
  iconKey = "bike",
  className,
}: VehicleIllustrationProps) {
  const key = (iconKey || "bike").toLowerCase().replace(/-/g, "_");

  if (key === "e_rickshaw" || key === "erickshaw") {
    return (
      <svg
        viewBox="0 0 64 48"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className={cn("h-9 w-11 shrink-0", className)}
        aria-hidden="true"
      >
        <path
          d="M14 14C14 10.6863 16.6863 8 20 8H45C48.3137 8 51 10.6863 51 14V26H14V14Z"
          fill="#ECFDF5"
          stroke="#059669"
          strokeWidth="2.2"
        />
        <path
          d="M11 10H53C54.1046 10 55 10.8954 55 12V13C55 14.1046 54.1046 15 53 15H11C9.89543 15 9 14.1046 9 13V12C9 10.8954 9.89543 10 11 10Z"
          fill="#059669"
        />
        <rect x="20" y="15" width="12" height="10" rx="1.5" fill="#A7F3D0" stroke="#047857" strokeWidth="1.5" />
        <rect x="35" y="15" width="11" height="10" rx="1.5" fill="#A7F3D0" stroke="#047857" strokeWidth="1.5" />
        <path d="M12 26H52C54.2091 26 56 27.7909 56 30V34H10V28C10 26.8954 10.8954 26 12 26Z" fill="#10B981" />
        <path d="M25 20L22 25H26L23 30" stroke="#FDE047" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
        <circle cx="17" cy="36" r="5.5" fill="#1E293B" stroke="#FFFFFF" strokeWidth="1.5" />
        <circle cx="17" cy="36" r="2" fill="#94A3B8" />
        <circle cx="47" cy="36" r="5.5" fill="#1E293B" stroke="#FFFFFF" strokeWidth="1.5" />
        <circle cx="47" cy="36" r="2" fill="#94A3B8" />
      </svg>
    );
  }

  if (key === "auto" || key === "auto_rickshaw") {
    return (
      <svg
        viewBox="0 0 64 48"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className={cn("h-9 w-11 shrink-0", className)}
        aria-hidden="true"
      >
        <path
          d="M15 16C15 11.5817 18.5817 8 23 8H42C46.4183 8 50 11.5817 50 16V26H15V16Z"
          fill="#FEF3C7"
          stroke="#D97706"
          strokeWidth="2.2"
        />
        <path d="M15 24H50L53 33H12L15 24Z" fill="#0F172A" />
        <path d="M15 24H50V27H15V24Z" fill="#F59E0B" />
        <rect x="19" y="14" width="12" height="9" rx="1.5" fill="#FFFBEB" stroke="#B45309" strokeWidth="1.5" />
        <rect x="34" y="14" width="11" height="9" rx="1.5" fill="#FFFBEB" stroke="#B45309" strokeWidth="1.5" />
        <circle cx="17" cy="36" r="5.5" fill="#1E293B" stroke="#FFFFFF" strokeWidth="1.5" />
        <circle cx="17" cy="36" r="2" fill="#94A3B8" />
        <circle cx="47" cy="36" r="5.5" fill="#1E293B" stroke="#FFFFFF" strokeWidth="1.5" />
        <circle cx="47" cy="36" r="2" fill="#94A3B8" />
      </svg>
    );
  }

  // Default: sleek Reisen Scooter / Two-Wheeler Bike
  return (
    <svg
      viewBox="0 0 64 48"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={cn("h-9 w-11 shrink-0", className)}
      aria-hidden="true"
    >
      <circle cx="16" cy="35" r="6" fill="#1E293B" stroke="#FFFFFF" strokeWidth="1.5" />
      <circle cx="16" cy="35" r="2.2" fill="#FB923C" />
      <circle cx="48" cy="35" r="6" fill="#1E293B" stroke="#FFFFFF" strokeWidth="1.5" />
      <circle cx="48" cy="35" r="2.2" fill="#FB923C" />
      <path
        d="M15 29L24 22H36L42 14H48"
        stroke="#0F172A"
        strokeWidth="2.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M16 26C19 22 28 21 35 23L42 30H24L16 26Z"
        fill="#EA580C"
      />
      <path d="M22 21H34" stroke="#0F172A" strokeWidth="3.2" strokeLinecap="round" />
      <circle cx="46" cy="18" r="2.2" fill="#FDE047" />
    </svg>
  );
}
