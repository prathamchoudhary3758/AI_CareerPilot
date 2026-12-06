"use client";

import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { RefreshCw } from "lucide-react";
import Navbar from "./Navbar";
import {
  clearAuthSession,
  fetchCurrentUser,
  getStoredToken,
} from "@/lib/api";

export default function AuthShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const isLoginRoute = pathname === "/login";
  const [authorized, setAuthorized] = useState<boolean>(isLoginRoute);

  useEffect(() => {
    if (isLoginRoute) {
      setAuthorized(true);
      return;
    }

    const token = getStoredToken();
    if (!token) {
      setAuthorized(false);
      router.replace("/login");
      return;
    }

    fetchCurrentUser(token)
      .then(() => {
        setAuthorized(true);
      })
      .catch(() => {
        clearAuthSession();
        setAuthorized(false);
        router.replace("/login");
      });
  }, [isLoginRoute, pathname, router]);

  if (isLoginRoute) {
    return <>{children}</>;
  }

  if (!authorized) {
    return (
      <div className="min-h-screen bg-white flex items-center justify-center">
        <div className="flex items-center gap-2 text-sm text-slate-500">
          <RefreshCw className="w-4 h-4 animate-spin" />
          <span>Verifying session...</span>
        </div>
      </div>
    );
  }

  return (
    <>
      <Navbar />
      <main className="flex-1 max-w-6xl w-full mx-auto px-4 sm:px-6 py-8">
        {children}
      </main>
      <footer className="border-t border-slate-200 bg-white py-6 text-center text-xs text-slate-500">
        <div className="max-w-6xl mx-auto px-4 flex flex-col sm:flex-row items-center justify-between gap-2">
          <p>© 2026 Career Co-Pilot. Built for focused job preparation.</p>
          <p className="text-slate-400">FastAPI backend • Next.js frontend</p>
        </div>
      </footer>
    </>
  );
}
