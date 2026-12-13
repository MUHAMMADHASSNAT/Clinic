"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

let cache: { multi_agent_enabled: boolean } | null = null;

/** Backend feature flags (cached for the page lifetime). Defaults to "off" if the call fails. */
export function useFeatures() {
  const [features, setFeatures] = useState(cache);
  useEffect(() => {
    if (cache) return;
    api.features().then((f) => { cache = f; setFeatures(f); }).catch(() => setFeatures({ multi_agent_enabled: false }));
  }, []);
  return { multiAgent: !!features?.multi_agent_enabled, loaded: features !== null };
}
