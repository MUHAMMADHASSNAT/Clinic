"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { createVoiceEngine, type VoiceEngine } from "@/lib/voice";

export type VoiceState = "idle" | "speaking" | "listening";

export function useVoiceAgent() {
  const engineRef = useRef<VoiceEngine | null>(null);
  const [state, setState] = useState<VoiceState>("idle");
  const [transcript, setTranscript] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [support, setSupport] = useState({ speak: false, listen: false, ready: false });
  const [muted, setMuted] = useState(false);
  const mutedRef = useRef(false);

  useEffect(() => {
    const engine = createVoiceEngine();
    engineRef.current = engine;
    engine.setCallbacks({
      onSpeakStart: () => setState("speaking"),
      onSpeakEnd: () => setState((s) => (s === "speaking" ? "idle" : s)),
      onListenStart: () => { setError(null); setState("listening"); },
      onListenEnd: () => setState((s) => (s === "listening" ? "idle" : s)),
      onTranscript: (text) => setTranscript(text),
      onError: (msg) => { setError(msg); setState("idle"); },
    });
    setSupport({ speak: engine.canSpeak, listen: engine.canListen, ready: true });
    return () => engine.dispose();
  }, []);

  const speak = useCallback(async (text: string) => {
    if (mutedRef.current) return;
    await engineRef.current?.speak(text);
  }, []);

  const listen = useCallback(() => {
    setTranscript("");
    engineRef.current?.startListening();
  }, []);

  const stopListening = useCallback(() => engineRef.current?.stopListening(), []);
  const stopAll = useCallback(() => {
    engineRef.current?.stopSpeaking();
    engineRef.current?.stopListening();
  }, []);

  const setLanguage = useCallback((lang: "en" | "ur") => engineRef.current?.setLanguage(lang), []);

  const toggleMute = useCallback(() => {
    mutedRef.current = !mutedRef.current;
    setMuted(mutedRef.current);
    if (mutedRef.current) engineRef.current?.stopSpeaking();
  }, []);

  return { state, transcript, setTranscript, error, setError, support, speak, listen, stopListening, stopAll, muted, toggleMute, setLanguage };
}
