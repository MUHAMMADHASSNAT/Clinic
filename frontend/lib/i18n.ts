"use client";
import { useCallback, useEffect, useState } from "react";

/** Patient-facing language: English or Roman Urdu (Urdu written in English letters). */
export type Lang = "en" | "ur";

const KEY = "hst-lang";
const EVENT = "hst-lang-change";

export function useLang() {
  const [lang, setLangState] = useState<Lang>("en");
  useEffect(() => {
    const read = () => setLangState((localStorage.getItem(KEY) as Lang) === "ur" ? "ur" : "en");
    read();
    window.addEventListener(EVENT, read);
    return () => window.removeEventListener(EVENT, read);
  }, []);
  const setLang = useCallback((l: Lang) => {
    localStorage.setItem(KEY, l);
    setLangState(l);
    window.dispatchEvent(new Event(EVENT));
  }, []);
  return { lang, setLang };
}

const T = {
  hi: { en: (n: string) => `Hi ${n}, I'm`, ur: (n: string) => `Assalam-o-alaikum ${n}, main hoon` },
  intro: {
    en: (n: number | string) => `I'll ask you ${n} short questions about how you feel. It takes about 3 minutes. Your doctor will review everything.`,
    ur: (n: number | string) => `Main aap se aap ki tabiyat ke baare mein ${n} chhote sawal poochunga. Takreeban 3 minute lagenge. Aap ka doctor sab kuch dekhega.`,
  },
  startTalking: { en: "Start talking", ur: "Bol kar jawab dein" },
  ratherType: { en: "I'd rather type", ur: "Likh kar jawab dein" },
  chooseLanguage: { en: "Language", ur: "Zubaan" },
  noVoice: { en: "Voice input isn't supported in this browser — you can type your answers instead.", ur: "Is browser mein awaz se jawab nahi diya ja sakta — aap likh kar jawab de sakte hain." },
  noQuestions: { en: "The clinic hasn't set up questions yet.", ur: "Clinic ne abhi sawal tayyar nahi kiye." },
  questionOf: { en: (a: number, b: number) => `Question ${a} of ${b}`, ur: (a: number, b: number) => `Sawal ${a} / ${b}` },
  questionOfUpTo: { en: (a: number, b: number) => `Question ${a} of up to ${b}`, ur: (a: number, b: number) => `Sawal ${a} (zyada se zyada ${b})` },
  followUps: { en: "A few quick follow-ups", ur: "Chand mazeed sawal" },
  specialistQs: { en: "Specialist questions", ur: "Specialist ke sawal" },
  done: { en: (p: number) => `${p}% done`, ur: (p: number) => `${p}% mukammal` },
  speaking: { en: "Codi is speaking…", ur: "Codi bol raha hai…" },
  listening: { en: "Listening… speak now", ur: "Sun raha hoon… ab bolein" },
  typeBelow: { en: "Type your answer below", ur: "Neeche apna jawab likhein" },
  tapMic: { en: "Tap the mic to answer", ur: "Jawab dene ke liye mic dabayein" },
  placeholder: { en: "Type your answer here…", ur: "Apna jawab yahan likhein… (Roman Urdu ya English)" },
  imListening: { en: "I'm listening…", ur: "Main sun raha hoon…" },
  answerHere: { en: "Your answer will appear here.", ur: "Aap ka jawab yahan nazar aayega." },
  mic: { en: "Mic", ur: "Mic" },
  stop: { en: "Stop", ur: "Rokein" },
  useVoice: { en: "Use voice", ur: "Awaz" },
  typeInstead: { en: "Type instead", ur: "Likhein" },
  repeat: { en: "Repeat", ur: "Dobara" },
  next: { en: "Next", ur: "Aage" },
  submit: { en: "Submit", ur: "Bhejein" },
  previous: { en: "Previous question", ur: "Pichhla sawal" },
  pleaseAnswer: { en: "Please answer the question, or type 'skip' if you prefer not to answer.", ur: "Barah-e-karam jawab dein, ya agar nahi batana chahte to 'skip' likhein." },
  clarify: { en: "Codi needs a clearer answer", ur: "Codi ko thora wazeh jawab chahiye" },
  talkingToCodi: { en: "Talking to Codi", ur: "Codi se baat" },
  assistant: { en: (n: string) => `${n} Assistant`, ur: (n: string) => `${n} Assistant` },
  connecting: { en: (n: string) => `Connecting you to the ${n} Assistant`, ur: (n: string) => `Aap ko ${n} Assistant se mila raha hoon` },
  connectingSub: { en: "Codi has shared your answers. The specialist assistant will ask a few more questions.", ur: "Codi ne aap ke jawab bhej diye hain. Specialist assistant chand mazeed sawal poochega." },
  sayHandoff: { en: (n: string) => `Thank you. I'm connecting you to the ${n} Assistant.`, ur: (n: string) => `Shukriya. Main aap ko ${n} Assistant se mila raha hoon.` },
  sayReady: { en: "Thank you. Your answers are going to the specialist review and safety check now.", ur: "Shukriya. Aap ke jawab ab specialist aur safety check ke liye ja rahe hain." },
  sayPreparing: { en: "Thank you. I'm preparing your report now.", ur: "Shukriya. Main ab aap ki report tayyar kar raha hoon." },
  sayEmergency: { en: "Your answers include emergency warning signs. Please go to the nearest emergency room or call for help now.", ur: "Aap ke jawabon mein khatre ki alamaat hain. Foran qareebi emergency jayein ya madad ke liye call karein." },
  emergencyTitle: { en: "Get emergency help now", ur: "Foran emergency madad lein" },
  emergencyText: {
    en: (f: string) => `Your answers include warning signs${f}. Go to the nearest Emergency Room or call your emergency number. Do not wait.`,
    ur: (f: string) => `Aap ke jawabon mein khatre ki alamaat hain${f}. Foran qareebi Emergency jayein ya emergency number par call karein. Intezar na karein.`,
  },
  call: { en: "Call", ur: "Call karein" },
  doctorAlerted: { en: "Your doctor has been alerted and your report is marked as top priority.", ur: "Aap ke doctor ko ittila de di gayi hai aur aap ki report sab se pehle dekhi jayegi." },
  seeReport: { en: "See my report", ur: "Meri report dekhein" },
  preparing: { en: "Preparing your report", ur: "Aap ki report tayyar ho rahi hai" },
  readingTest: { en: "Reading your test report", ur: "Aap ki test report parhi ja rahi hai" },
  usually: { en: "This usually takes less than a minute. You can stay on this page.", ur: "Is mein aam taur par ek minute se kam lagta hai. Isi page par rahein." },
  stepsMulti: { en: ["Analyzing your answers", "Specialist review", "Safety check", "Sent to your doctor"], ur: ["Jawabon ka jaiza", "Specialist ka jaiza", "Safety check", "Doctor ko bhej diya"] },
  stepsBase: { en: ["Saving your answers", "Analysing your symptoms", "Generating your report"], ur: ["Jawab mehfooz ho rahe hain", "Alamaat ka jaiza", "Report ban rahi hai"] },
  stepsLab: { en: ["Uploading your report", "Reading test values", "Updating your assessment"], ur: ["Report upload ho rahi hai", "Test ki values parhi ja rahi hain", "Jaiza update ho raha hai"] },
  almostDone: { en: (n: string) => `Almost done, ${n}`, ur: (n: string) => `Bas thora sa baqi hai, ${n}` },
  needTest: { en: "Your first assessment is ready. Your doctor needs one test result to be sure.", ur: "Pehla jaiza tayyar hai. Yaqeeni banane ke liye doctor ko ek test ka nateeja chahiye." },
  thanks: { en: (n: string) => `Thank you, ${n}`, ur: (n: string) => `Shukriya, ${n}` },
  prelim: { en: "Here is your preliminary report. Your doctor will review it.", ur: "Yeh aap ki ibtidai report hai. Aap ka doctor isay dekhega." },
  newCheckin: { en: "Start a new check-in", ur: "Naya check-in shuru karein" },
  signOut: { en: "Sign out", ur: "Sign out" },
} as const;

type Dict = typeof T;
export function t<K extends keyof Dict>(key: K, lang: Lang): Dict[K]["en"] {
  return (T[key][lang] ?? T[key].en) as Dict[K]["en"];
}
