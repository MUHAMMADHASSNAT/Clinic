/**
 * Voice engine abstraction for Codi.
 *
 * The patient UI only talks to this interface, so the browser Web Speech engine
 * can later be swapped for Vapi, OpenAI Realtime, Deepgram etc. by writing a new
 * class that implements VoiceEngine and returning it from createVoiceEngine().
 */
export interface VoiceCallbacks {
  onSpeakStart?: () => void;
  onSpeakEnd?: () => void;
  onListenStart?: () => void;
  onListenEnd?: () => void;
  /** interim = still being spoken; final = confirmed text */
  onTranscript?: (text: string, isFinal: boolean) => void;
  onError?: (message: string) => void;
}

export interface VoiceEngine {
  readonly name: string;
  readonly canSpeak: boolean;
  readonly canListen: boolean;
  setCallbacks(cb: VoiceCallbacks): void;
  /** "en" = English, "ur" = Urdu speech (questions are shown in Roman Urdu). */
  setLanguage(lang: "en" | "ur"): void;
  speak(text: string): Promise<void>;
  stopSpeaking(): void;
  startListening(): void;
  stopListening(): void;
  dispose(): void;
}
