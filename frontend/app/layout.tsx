import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "SpreadLab",
  description: "Options spread backtester",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
