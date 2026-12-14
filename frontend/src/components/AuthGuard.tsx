"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { createClient } from "@/lib/supabase";
import { normalizePath } from "@/lib/utils";

/**
 * Client-side auth gate replacing the (static-export-incompatible) middleware.
 * Redirects unauthenticated visitors to `/login` and signed-in visitors away
 * from it.
 */
export function AuthGuard({ children }: { children: React.ReactNode }) {
  const pathname = normalizePath(usePathname());
  const router = useRouter();
  const [checking, setChecking] = useState(true);
  const isLogin = pathname === "/login";

  useEffect(() => {
    let cancelled = false;
    const supabase = createClient();

    void supabase.auth
      .getSession()
      .then(({ data }) => {
        if (cancelled) return;
        const authed = Boolean(data.session);
        if (!authed && !isLogin) {
          router.replace("/login");
          return;
        }
        if (authed && isLogin) {
          router.replace("/");
          return;
        }
        setChecking(false);
      })
      .catch(() => {
        if (cancelled) return;
        if (!isLogin) {
          router.replace("/login");
          return;
        }
        setChecking(false);
      });

    const { data: subscription } = supabase.auth.onAuthStateChange(
      (_event, session) => {
        if (!session && !isLogin) {
          router.replace("/login");
        }
      }
    );

    return () => {
      cancelled = true;
      subscription.subscription.unsubscribe();
    };
  }, [isLogin, router]);

  if (checking && !isLogin) {
    return (
      <div className="flex h-screen w-screen items-center justify-center text-sm text-slate-500">
        Loading workspace...
      </div>
    );
  }

  return <>{children}</>;
}
