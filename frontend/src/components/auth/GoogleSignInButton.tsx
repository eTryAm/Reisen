"use client";

import * as React from "react";
import { Loader2 } from "lucide-react";
import { toast } from "@/components/ui/Toast";

declare global {
  interface Window {
    google?: {
      accounts?: {
        id?: {
          initialize: (config: {
            client_id: string;
            callback: (response: { credential?: string }) => void;
            auto_select?: boolean;
            ux_mode?: "popup" | "redirect";
          }) => void;
          renderButton: (
            parent: HTMLElement,
            options: {
              theme?: "outline" | "filled_blue" | "filled_black";
              size?: "large" | "medium" | "small";
              text?: "signin_with" | "signup_with" | "continue_with" | "signin";
              shape?: "rectangular" | "pill" | "circle" | "square";
              logo_alignment?: "left" | "center";
              width?: number;
            }
          ) => void;
        };
      };
    };
  }
}

interface GoogleSignInButtonProps {
  clientId?: string | null;
  providersLoading?: boolean;
  isSubmitting?: boolean;
  onCredential: (idToken: string) => void;
}

const GSI_SCRIPT_SRC = "https://accounts.google.com/gsi/client";

function GoogleLogo() {
  return (
    <svg className="h-5 w-5 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"
      />
      <path
        fill="#FBBC05"
        d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"
      />
      <path
        fill="#EA4335"
        d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"
      />
    </svg>
  );
}

export function GoogleSignInButton({
  clientId,
  providersLoading = false,
  isSubmitting = false,
  onCredential,
}: GoogleSignInButtonProps) {
  const buttonContainerRef = React.useRef<HTMLDivElement | null>(null);
  const callbackRef = React.useRef(onCredential);
  callbackRef.current = onCredential;

  const [gsiReady, setGsiReady] = React.useState(false);
  const [scriptFailed, setScriptFailed] = React.useState(false);

  const effectiveClientId = (clientId || "").trim();

  React.useEffect(() => {
    if (!effectiveClientId || typeof window === "undefined") {
      setGsiReady(false);
      return;
    }

    let cancelled = false;

    const initGsi = () => {
      if (cancelled || !window.google?.accounts?.id || !buttonContainerRef.current) {
        return;
      }
      try {
        window.google.accounts.id.initialize({
          client_id: effectiveClientId,
          callback: (resp) => {
            if (resp?.credential) {
              callbackRef.current(resp.credential);
            }
          },
          auto_select: false,
          ux_mode: "popup",
        });

        const containerWidth = Math.min(
          392,
          Math.max(260, buttonContainerRef.current.offsetWidth || 360)
        );
        buttonContainerRef.current.innerHTML = "";
        window.google.accounts.id.renderButton(buttonContainerRef.current, {
          theme: "outline",
          size: "large",
          text: "continue_with",
          shape: "rectangular",
          logo_alignment: "center",
          width: containerWidth,
        });
        setGsiReady(true);
        setScriptFailed(false);
      } catch {
        setScriptFailed(true);
      }
    };

    if (window.google?.accounts?.id) {
      initGsi();
      return () => {
        cancelled = true;
      };
    }

    const existingScript = document.querySelector<HTMLScriptElement>(
      `script[src="${GSI_SCRIPT_SRC}"]`
    );
    const script = existingScript || document.createElement("script");
    if (!existingScript) {
      script.src = GSI_SCRIPT_SRC;
      script.async = true;
      script.defer = true;
      document.head.appendChild(script);
    }

    const onLoad = () => initGsi();
    const onError = () => {
      if (!cancelled) setScriptFailed(true);
    };

    script.addEventListener("load", onLoad);
    script.addEventListener("error", onError);

    return () => {
      cancelled = true;
      script.removeEventListener("load", onLoad);
      script.removeEventListener("error", onError);
    };
  }, [effectiveClientId]);

  const handleFallbackClick = () => {
    if (providersLoading) return;
    if (!effectiveClientId) {
      toast.info(
        "Google Sign-In setup needed",
        "Add GOOGLE_CLIENT_ID in Render Environment Settings to activate 1-click Google login."
      );
      return;
    }
    if (scriptFailed) {
      toast.error(
        "Google script blocked",
        "Please allow accounts.google.com in your browser or use Mobile/Email Sign In below."
      );
      return;
    }
    toast.info("Loading Google Sign-In...", "Please try tapping Continue with Google again.");
  };

  return (
    <div className="relative w-full">
      {effectiveClientId && !scriptFailed && (
        <div
          ref={buttonContainerRef}
          className={gsiReady ? "flex min-h-[44px] w-full justify-center" : "hidden"}
        />
      )}

      {(!effectiveClientId || scriptFailed || !gsiReady) && (
        <button
          type="button"
          onClick={handleFallbackClick}
          disabled={isSubmitting}
          className="flex h-11 w-full items-center justify-center gap-3 rounded-xl border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-800 shadow-sm transition-colors hover:bg-slate-50 active:bg-slate-100 disabled:opacity-60"
        >
          <GoogleLogo />
          <span>Continue with Google</span>
        </button>
      )}

      {isSubmitting && (
        <div className="absolute inset-0 flex items-center justify-center gap-2 rounded-xl bg-white/90 text-sm font-medium text-text-primary backdrop-blur-[1px]">
          <Loader2 className="h-4 w-4 animate-spin text-brand-500" />
          Signing in with Google...
        </div>
      )}
    </div>
  );
}
