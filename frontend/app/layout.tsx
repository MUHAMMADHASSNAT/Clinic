import type { Metadata, Viewport } from "next";
import { Plus_Jakarta_Sans } from "next/font/google";
import { Providers } from "@/components/providers";
import "@/styles/globals.css";

const font = Plus_Jakarta_Sans({ subsets: ["latin"], variable: "--font-sans", display: "swap" });

export const metadata: Metadata = {
  title: { default: "HST Clinic — AI-assisted care", template: "%s · HST Clinic" },
  description: "Talk to Codi, our voice assistant, and get a doctor-reviewed preliminary health report.",
  applicationName: "HST Clinic",
  appleWebApp: { capable: true, title: "HST Clinic", statusBarStyle: "default" },
  icons: { apple: "/icons/apple-touch-icon.png" },
  formatDetection: { telephone: false },
};

export const viewport: Viewport = {
  viewportFit: "cover",
  themeColor: [{ media: "(prefers-color-scheme: light)", color: "#f0fdfa" }, { media: "(prefers-color-scheme: dark)", color: "#020617" }],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className={`${font.variable} font-sans`}>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
