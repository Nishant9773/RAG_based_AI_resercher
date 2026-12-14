import type { Metadata } from "next";
import { Suspense } from "react";
import { AuthGuard } from "@/components/AuthGuard";
import { Sidebar } from "@/components/Sidebar";
import "./globals.css";

export const metadata: Metadata = {
  title: "AI Research Assistant",
  description:
    "Upload research PDFs, ask questions with page-level citations, summarize, and compare papers.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="font-sans antialiased bg-slate-50 text-slate-900">
        <div className="flex h-screen w-screen overflow-hidden">
          <AuthGuard>
            <Suspense fallback={null}>
              <Sidebar />
            </Suspense>
            <main className="flex-1 min-w-0 h-screen overflow-y-auto">
              {children}
            </main>
          </AuthGuard>
        </div>
      </body>
    </html>
  );
}
