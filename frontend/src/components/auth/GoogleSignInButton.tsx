"use client";

import * as React from "react";
import { Loader2 } from "lucide-react";
import { toast } from "@/components/ui/Toast";
import { GoogleAuthPayload } from "@/types/auth";

interface GoogleTokenResponse {
  access_token?: string;
  error?: string;
  error_description?: string;
}

interface GoogleTokenClient {
  requestAccessToken: (overrideConfig?: { prompt?: string }) => void;
}

declare global {
  interface Window {
    google?: {
      accounts?: {
        oauth2?: {
          initTokenClient: (config: {
            client_id: string;
            scope: string;
            callback: (response: GoogleTokenResponse) => void;
            error_callback?: (err: { type?: string; message?: string }) => void;
          }) => GoogleTokenClient;
        };
      };
    };
  }
}

interface GoogleSignInButtonProps {
  clientId?: string | null;
  providersLoading?: boolean;
  isSubmitting?: boolean;
  onCredential: (payload: GoogleAuthPayload) => void;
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
  const callbackRef = React.useRef(onCredential);
  callbackRef.current = onCredential;
  const tokenClientRef = React.useRef<GoogleTokenClient | null>(null);

  const [openingPopup, setOpeningPopup] = React.useState(false);
  const [scriptFailed, setScriptFailed] = React.useState(false);

  const effectiveClientId = (clientId || "").trim();

  React.useEffect(() => {
    tokenClientRef.current = null;
    if (!effectiveClientId || typeof window === "undefined") {
      return;
    }

    let cancelled = false;

    const initTokenClient = () => {
      if (cancelled || !window.google?.accounts?.oauth2) return;
      try {
        tokenClientRef.current = window.google.accounts.oauth2.initTokenClient({
          client_id: effectiveClientId,
          scope: "openid email profile",
          callback: (resp) => {
            setOpeningPopup(false);
            if (resp?.access_token) {
              callbackRef.current({ access_token: resp.access_token });
              return;
            }
            if (resp?.error && resp.error !== "access_denied") {
              toast.error(
                "Google Sign-In failed",
                resp.error_description || "Unable to complete Google sign in."
              );
            }
          },
          error_callback: (err) => {
            setOpeningPopup(false);
            if (err?.type === "popup_failed_to_open") {
              toast.error(
                "Popup blocked",
                "Please allow popups for this site to sign in with Google."
              );
            }
          },
        });
        setScriptFailed(false);
      } catch {
        setScriptFailed(true);
      }
    };

    if (window.google?.accounts?.oauth2) {
      initTokenClient();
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

    const onLoad = () => initTokenClient();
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

  const handleClick = () => {
    if (providersLoading || isSubmitting || openingPopup) return;
    if (!effectiveClientId) {
      toast.info(
        "Google Sign-In setup needed",
        "Add GOOGLE_CLIENT_ID in Render Environment Settings to activate Google login."
      );
      return;
    }
    if (scriptFailed || !tokenClientRef.current) {
      toast.error(
        "Google Sign-In unavailable",
        "Allow accounts.google.com popups/scripts or sign in with your password above."
      );
      return;
    }
    setOpeningPopup(true);
    const timeoutId = window.setTimeout(() => {
      setOpeningPopup(false);
    }, 45000);
    const onFocusBack = () => {
      window.setTimeout(() => {
        setOpeningPopup(false);
        window.clearTimeout(timeoutId);
      }, 900);
      window.removeEventListener("focus", onFocusBack);
    };
    window.addEventListener("focus", onFocusBack, { once: true });
    tokenClientRef.current.requestAccessToken({ prompt: "select_account" });
  };

  const busy = isSubmitting || openingPopup;

  return (
    <button
      type="button"
      onClick={handleClick}
      disabled={busy || providersLoading}
      className="flex h-11 w-full items-center justify-center gap-3 rounded-xl border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-800 shadow-sm transition-colors hover:bg-slate-50 active:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-60"
    >
      {busy ? (
        <>
          <Loader2 className="h-4 w-4 animate-spin text-brand-500" />
          <span>{isSubmitting ? "Signing in with Google..." : "Choose Google account..."}</span>
        </>
      ) : (
        <>
          <GoogleLogo />
          <span>Continue with Google</span>
        </>
      )}
    </button>
  );
}
