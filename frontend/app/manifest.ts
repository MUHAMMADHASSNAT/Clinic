import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    id: "/",
    name: "HST Clinic — AI-assisted care",
    short_name: "HST Clinic",
    description: "Talk to Codi, get a preliminary health report, and have it reviewed by your doctor.",
    start_url: "/?source=pwa",
    scope: "/",
    display: "standalone",
    display_override: ["window-controls-overlay", "standalone"],
    orientation: "any",
    background_color: "#f0fdfa",
    theme_color: "#0d9488",
    categories: ["health", "medical"],
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/icons/maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
    shortcuts: [
      { name: "Start a check-in", short_name: "Check-in", url: "/patient", icons: [{ src: "/icons/icon-192.png", sizes: "192x192" }] },
      { name: "Doctor dashboard", short_name: "Dashboard", url: "/doctor", icons: [{ src: "/icons/icon-192.png", sizes: "192x192" }] },
    ],
  };
}
