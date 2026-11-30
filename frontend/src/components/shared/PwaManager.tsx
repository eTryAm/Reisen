"use client";

import * as React from "react";

export function PwaProvider({ children }: { children: React.ReactNode }) {
  React.useEffect(() => {
    if (
      typeof window === "undefined" ||
      !("serviceWorker" in navigator) ||
      process.env.NODE_ENV !== "production"
    ) {
      return;
    }

    let registrationRef: ServiceWorkerRegistration | null = null;
    navigator.serviceWorker
      .register("/sw.js", { scope: "/", updateViaCache: "none" })
      .then((reg) => {
        registrationRef = reg;
        reg.update().catch(() => undefined);
      })
      .catch(() => undefined);

    const handleFocus = () => {
      registrationRef?.update().catch(() => undefined);
    };

    window.addEventListener("focus", handleFocus);
    return () => window.removeEventListener("focus", handleFocus);
  }, []);

  return <>{children}</>;
}
