import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Threatenx // Incident Portal",
  description: "Collaborative multi-agent cybersecurity incident response",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
