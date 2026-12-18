import "./globals.css";
import type { ReactNode } from "react";

export const metadata = { title: "ForgeAI — the agent that builds agents" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
