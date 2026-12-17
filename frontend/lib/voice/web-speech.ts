import type { VoiceCallbacks, VoiceEngine } from "./types";

/* Minimal typings for the (still prefixed in some browsers) SpeechRecognition API. */
interface SRAlternative { transcript: string }
interface SRResult { isFinal: boolean; 0: SRAlternative; length: number }
interface SREvent { resultIndex: number; results: { length: number; [i: number]: SRResult } }
interface SRErrorEvent { error: string }
interface SpeechRecognitionLike {
  lang: string; continuous: boolean; interimResults: boolean;
  onstart: (() => void) | null; onend: (() => void) | null;
  onresult: ((e: SREvent) => void) | null; onerror: ((e: SRErrorEvent) => void) | null;
  start(): void; stop(): void; abort(): void;
}

function getRecognitionCtor(): (new () => SpeechRecognitionLike) | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as Record<string, unknown>;
  return (w.SpeechRecognition || w.webkitSpeechRecognition || null) as (new () => SpeechRecognitionLike) | null;
}

const ERRORS: Record<string, string> = {
  "not-allowed": "Microphone access was blocked. Please allow the microphone or type your answer instead.",
  "service-not-allowed": "Speech recognition is not available. Please type your answer instead.",
  "no-speech": "I didn't hear anything. Tap the mic and try again.",
  "audio-capture": "No microphone was found. Please type your answer instead.",
  network: "Speech service needs an internet connection. Please type your answer instead.",
};

export class WebSpeechEngine implements VoiceEngine {
  readonly name = "web-speech";
  readonly canSpeak: boolean;
  readonly canListen: boolean;
  private cb: VoiceCallbacks = {};
  private rec: SpeechRecognitionLike | null = null;
  private finalText = "";
  private voice: SpeechSynthesisVoice | null = null;
  private ui: "en" | "ur" = "en";
  /** language for speech recognition (what the patient says) */
  private listenLang = "en-US";

  constructor(private lang = "en-US") {
    this.canSpeak = typeof window !== "undefined" && "speechSynthesis" in window;
    this.canListen = !!getRecognitionCtor();
    this.listenLang = lang;
    if (this.canSpeak) {
      const pick = () => this.pickVoice();
      pick();
      window.speechSynthesis.onvoiceschanged = pick;
    }
  }

  private pickVoice() {
    const voices = window.speechSynthesis.getVoices();
    if (this.ui === "ur") {
      // Roman Urdu text reads most naturally with a South Asian English voice.
      this.voice = voices.find((v) => /en-(IN|PK)/i.test(v.lang)) || voices.find((v) => /^en/i.test(v.lang)) || null;
      this.lang = this.voice?.lang || "en-IN";
      return;
    }
    this.voice =
      voices.find((v) => /en-(US|GB)/i.test(v.lang) && /female|samantha|aria|jenny|google us english|zira/i.test(v.name)) ||
      voices.find((v) => /^en/i.test(v.lang)) || null;
    this.lang = "en-US";
  }

  setLanguage(lang: "en" | "ur") {
    this.ui = lang;
    // Urdu speech is recognised as Urdu (the backend understands Urdu script and Roman Urdu).
    this.listenLang = lang === "ur" ? "ur-PK" : "en-US";
    if (this.canSpeak) this.pickVoice();
  }

  setCallbacks(cb: VoiceCallbacks) {
    this.cb = cb;
  }

  speak(text: string): Promise<void> {
    if (!this.canSpeak) return Promise.resolve();
    this.stopSpeaking();
    return new Promise((resolve) => {
      const u = new SpeechSynthesisUtterance(text);
      u.lang = this.lang;
      u.rate = 0.98;
      u.pitch = 1.05;
      if (this.voice) u.voice = this.voice;
      u.onstart = () => this.cb.onSpeakStart?.();
      const done = () => { this.cb.onSpeakEnd?.(); resolve(); };
      u.onend = done;
      u.onerror = done;
      window.speechSynthesis.speak(u);
    });
  }

  stopSpeaking() {
    if (this.canSpeak && window.speechSynthesis.speaking) {
      window.speechSynthesis.cancel();
      this.cb.onSpeakEnd?.();
    }
  }

  startListening() {
    const Ctor = getRecognitionCtor();
    if (!Ctor) {
      this.cb.onError?.("Voice input is not supported in this browser. Please type your answer.");
      return;
    }
    this.stopSpeaking();
    this.rec?.abort();
    const rec = new Ctor();
    rec.lang = this.listenLang;
    rec.continuous = true;
    rec.interimResults = true;
    this.finalText = "";
    rec.onstart = () => this.cb.onListenStart?.();
    rec.onend = () => { this.cb.onListenEnd?.(); if (this.rec === rec) this.rec = null; };
    rec.onerror = (e) => { if (e.error !== "aborted") this.cb.onError?.(ERRORS[e.error] || "Voice input failed. Please type instead."); };
    rec.onresult = (e) => {
      let interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const r = e.results[i]!;
        if (r.isFinal) this.finalText += r[0].transcript + " ";
        else interim += r[0].transcript;
      }
      const text = (this.finalText + interim).replace(/\s+/g, " ").trim();
      this.cb.onTranscript?.(text, interim === "");
    };
    this.rec = rec;
    try {
      rec.start();
    } catch {
      this.cb.onError?.("Could not start the microphone. Please try again.");
    }
  }

  stopListening() {
    this.rec?.stop();
  }

  dispose() {
    this.rec?.abort();
    this.rec = null;
    if (this.canSpeak) window.speechSynthesis.cancel();
  }
}
