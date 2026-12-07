"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Briefcase, Terminal, LogOut, User } from "lucide-react";
import BackendStatusBadge from "./BackendStatusBadge";
import ResumeSwitcher from "./ResumeSwitcher";
import { AuthUser, clearAuthSession, getStoredUser } from "@/lib/api";

export default function Navbar() {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);

  useEffect(() => {
    setUser(getStoredUser());
  }, [pathname]);

  const handleLogout = () => {
    clearAuthSession();
    router.replace("/login");
  };

  const navLinks = [
    { href: "/", label: "Overview" },
    { href: "/copilot", label: "Auto Co-Pilot" },
    { href: "/resume", label: "Resume Review" },
    { href: "/jobs", label: "Job Matches" },
    { href: "/coverletter", label: "Cover Letter" },
    { href: "/interview", label: "Interview Practice" },
  ];

  return (
    <header className="sticky top-0 z-50 w-full bg-white border-b border-slate-200 px-4 sm:px-6 py-3">
      <div className="max-w-6xl mx-auto flex items-center justify-between">
        {/* Brand */}
        <Link href="/" className="flex items-center gap-3 group">
          <div className="w-9 h-9 rounded-lg bg-slate-900 text-white flex items-center justify-center font-medium shadow-xs">
            <Briefcase className="w-5 h-5 text-slate-100" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-semibold text-base text-slate-900 group-hover:text-blue-600 transition-colors">
                Career Co-Pilot
              </span>
              <span className="px-1.5 py-0.5 text-[11px] font-medium rounded bg-slate-100 text-slate-600 border border-slate-200">
                v1.0
              </span>
            </div>
            <p className="text-xs text-slate-500 hidden sm:block">Application & Interview Workspace</p>
          </div>
        </Link>

        {/* Center Nav Links */}
        <nav className="hidden md:flex items-center gap-1">
          {navLinks.map((link) => {
            const isActive = pathname === link.href;
            return (
              <Link
                key={link.href}
                href={link.href}
                className={`px-3 py-1.5 rounded-md text-sm font-medium transition-colors flex items-center gap-1.5 ${
                  isActive
                    ? "bg-slate-100 text-slate-900 font-semibold"
                    : "text-slate-600 hover:text-slate-900 hover:bg-slate-50"
                }`}
              >
                <span>{link.label}</span>
              </Link>
            );
          })}
        </nav>

        {/* Status & Docs */}
        <div className="flex items-center gap-2.5">
          <ResumeSwitcher />
          <BackendStatusBadge />
          <a
            href="http://127.0.0.1:8000/docs"
            target="_blank"
            rel="noreferrer"
            className="hidden sm:flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium rounded-md text-slate-600 hover:text-slate-900 bg-white hover:bg-slate-50 border border-slate-200 transition-colors"
          >
            <Terminal className="w-3.5 h-3.5 text-slate-500" />
            <span>API Docs</span>
          </a>
          {user && (
            <div className="flex items-center gap-2 pl-2 border-l border-slate-200">
              <span className="hidden lg:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-slate-100 text-xs font-medium text-slate-700">
                <User className="w-3.5 h-3.5 text-slate-500" />
                <span>{user.username}</span>
              </span>
              <button
                type="button"
                onClick={handleLogout}
                title="Sign out"
                className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-md text-slate-600 hover:text-rose-700 bg-white hover:bg-rose-50 border border-slate-200 hover:border-rose-200 transition-colors cursor-pointer"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Sign Out</span>
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
