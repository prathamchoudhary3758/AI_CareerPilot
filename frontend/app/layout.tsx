import type { Metadata } from "next";
import "./globals.css";
import AuthShell from "@/components/AuthShell";

export const metadata: Metadata = {
  title: "Career Co-Pilot — Practical Job Search & Application Assistant",
  description: "An organized workspace for resume analysis, targeted job discovery, application preparation, and interview practice.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-50 text-slate-900 antialiased flex flex-col font-sans">
        <AuthShell>{children}</AuthShell>
      </body>
    </html>
  );
}
