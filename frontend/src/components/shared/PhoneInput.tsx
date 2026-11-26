"use client";

import * as React from "react";
import { CheckCircle2 } from "lucide-react";
import { cn } from "@/lib/utils";

interface PhoneInputProps {
  value: string;
  onChange: (digits: string) => void;
  label?: string;
  error?: string;
  disabled?: boolean;
  className?: string;
}

export function PhoneInput({
  value,
  onChange,
  label = "Mobile Number",
  error,
  disabled = false,
  className,
}: PhoneInputProps) {
  const inputId = React.useId();
  const isValid = /^[6-9]\d{9}$/.test(value);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const cleaned = e.target.value.replace(/\D/g, "").slice(0, 10);
    onChange(cleaned);
  };

  return (
    <div className={cn("w-full space-y-1.5", className)}>
      {label && (
        <label
          htmlFor={inputId}
          className="block text-sm font-medium text-text-primary"
        >
          {label}
        </label>
      )}
      <div
        className={cn(
          "flex h-11 items-center overflow-hidden rounded-lg border bg-surface-primary transition-colors focus-within:ring-2 focus-within:ring-brand-500 focus-within:ring-offset-1",
          error ? "border-status-error" : "border-surface-border",
          disabled && "bg-surface-secondary opacity-60"
        )}
      >
        <span className="flex h-full items-center border-r border-surface-border bg-surface-secondary px-3 text-sm font-semibold text-text-secondary select-none">
          🇮🇳 +91
        </span>
        <input
          id={inputId}
          type="tel"
          inputMode="numeric"
          autoComplete="tel-national"
          placeholder="9876543210"
          disabled={disabled}
          value={value}
          onChange={handleChange}
          className="h-full w-full bg-transparent px-3 text-sm font-medium tracking-wide text-text-primary placeholder:text-text-muted focus:outline-none"
        />
        {isValid && (
          <span className="pr-3 text-status-success" title="Valid Indian mobile number">
            <CheckCircle2 className="h-4 w-4" />
          </span>
        )}
      </div>
      {error ? (
        <p className="text-xs text-status-error" role="alert">
          {error}
        </p>
      ) : (
        <p className="text-xs text-text-muted">
          {value.length > 0 && !isValid
            ? `${value.length}/10 digits (starts with 6-9)`
            : "Enter your 10-digit Indian mobile number"}
        </p>
      )}
    </div>
  );
}
