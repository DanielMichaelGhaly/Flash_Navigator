import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Flash Navigator — Voice-Controlled Web Automation",
  description:
    "See, Hear, and Speak — a multimodal AI agent that navigates the web through voice commands.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen overflow-hidden">{children}</body>
    </html>
  );
}
