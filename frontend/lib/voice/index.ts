import type { VoiceEngine } from "./types";
import { WebSpeechEngine } from "./web-speech";

export type { VoiceEngine, VoiceCallbacks } from "./types";

/** Swap point: return a VapiEngine / RealtimeEngine here later (e.g. based on an env flag). */
export function createVoiceEngine(): VoiceEngine {
  return new WebSpeechEngine("en-US");
}
