import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "SecondServe — Demand & Surplus Intelligence",
  description: "AI-assisted production planning for independent bakeries.",
  icons: { icon: "/logo.jpg" },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
