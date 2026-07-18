import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "JobHunter AI",
  description: "AI that finds and tailors jobs to your resume.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="border-b border-slate-200 dark:border-slate-800">
          <nav className="mx-auto flex max-w-4xl items-center justify-between px-4 py-3">
            <Link href="/" className="font-semibold text-brand">
              JobHunter AI
            </Link>
            <div className="flex gap-4 text-sm">
              <Link href="/" className="hover:text-brand">
                Upload
              </Link>
              <Link href="/profile" className="hover:text-brand">
                Profile
              </Link>
              <Link href="/jobs" className="hover:text-brand">
                Jobs
              </Link>
              <Link href="/matches" className="hover:text-brand">
                Matches
              </Link>
              <Link href="/tracker" className="hover:text-brand">
                Tracker
              </Link>
              <Link href="/searches" className="hover:text-brand">
                Searches
              </Link>
              <Link href="/digests" className="hover:text-brand">
                Digests
              </Link>
              <Link href="/analytics" className="hover:text-brand">
                Analytics
              </Link>
            </div>
          </nav>
        </header>
        <main className="mx-auto max-w-4xl px-4 py-8">{children}</main>
      </body>
    </html>
  );
}
