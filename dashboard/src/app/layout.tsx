import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ScoutScholar Dashboard",
  description: "Autonomous scholarship review console",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
