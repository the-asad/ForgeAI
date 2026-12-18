import "./globals.css";
import type { ReactNode } from "react";

export const metadata = {
  title: "ForgeAI · Autonomous Agent Factory",
  description: "Build trustworthy, document-grounded AI agents from a brief and your documents.",
};

export const viewport = { themeColor: "#f5f5ef" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen">{children}</body>
    </html>
  );
}
