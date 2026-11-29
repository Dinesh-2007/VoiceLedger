/**
 * Wake-word, sleep-command, and hands-free voice confirmation helpers.
 *
 * Wake-word detection runs on transcribed speech while the app is active in
 * Hands-Free Wake Mode (Expo Go cannot wake a locked/screen-off device without
 * a custom native Android ForegroundService + on-device DSP/hotword engine).
 */

export const WAKE_WORDS: readonly string[] = [
  "hey voiceledger",
  "hey voice ledger",
  "hey voice ledgers",
  "hey voice legend",
  "hey voice logger",
  "hey voiceletter",
  "hey boys ledger",
  "okay voiceledger",
  "okay voice ledger",
  "ok voiceledger",
  "ok voice ledger",
  "ok ledger",
  "okay ledger",
  "a voice ledger",
  "voiceledger",
  "voice ledger",
  "hey ledger",
  "hey voice",
  "namaste dukaan",
  "namaste dukan",
  "namaste shop",
  "hello shop",
  "sun bhai",
  "sunbye",
  "suno bhai",
  // Whisper returns native script when the shopkeeper speaks Tamil, Hindi or
  // Telugu, so the wake word has to exist in that script too.
  "ஹே வாய்ஸ்லெட்ஜர்",
  "ஹே வாய்ஸ் லெட்ஜர்",
  "ஏய் வாய்ஸ்லெட்ஜர்",
  "வாய்ஸ்லெட்ஜர்",
  "வாய்ஸ் லெட்ஜர்",
  "ஹே லெட்ஜர்",
  "ஹலோ ஷாப்",
  "நமஸ்தே துகான்",
  "நமஸ்தே துக்கான்",
  "சொல் பாய்",
  "சொல்லு பாய்",
  "ஹே வாய்ஸ்லெட்ஜெர்",
  "வாய்ஸ்லெட்ஜெர்",
  "हे वॉइसलेजर",
  "हे वॉयसलेजर",
  "वॉइसलेजर",
  "वॉयसलेजर",
  "हे लेजर",
  "हैलो शॉप",
  "नमस्ते दुकान",
  "सुन भाई",
  "హే వాయిస్లెడ్జర్",
  "వాయిస్లెడ్జర్",
  "హే లెడ్జర్",
  "నమస్తే దుకాణ్",
];

export const DISPLAY_WAKE_WORDS: readonly string[] = [
  "Hey VoiceLedger",
  "Ok VoiceLedger",
  "VoiceLedger",
  "Hey Ledger",
  "Namaste Dukaan",
  "Hello Shop",
  "Sun Bhai",
];

const SLEEP_PHRASES = [
  "go sleep",
  "go to sleep",
  "sleep now",
  "sleep",
  "stop listening",
  "stop voiceledger",
  "stop voice ledger",
  "band karo",
  "pothum",
  "podhum",
  "niruthu",
  "aapu",
  // Tamil
  "தூங்கு",
  "தூங்கு போ",
  "போதும்",
  "நிறுத்து",
  "ஆப்பு",
  "கேட்க வேண்டாம்",
  "நிறுத்து வாய்ஸ்லெட்ஜர்",
  // Hindi
  "सो जाओ",
  "बंद करो",
  "रुको",
  "सुनना बंद करो",
  // Telugu
  "నిద్రపో",
  "ఆపు",
  "ఆపండి",
  "వినడం ఆపు",
];

const CONFIRM_WORDS = new Set([
  "yes",
  "yeah",
  "yep",
  "confirm",
  "confirmed",
  "save",
  "save it",
  "ok",
  "okay",
  "done",
  "proceed",
  "haan",
  "ha",
  "han",
  "sari",
  "seri",
  "avunu",
  "aam",
  // Native script
  "சரி",
  "ஆமாம்",
  "ஆம்",
  "ஓகே",
  "சேமி",
  "हाँ",
  "हां",
  "ठीक है",
  "सही है",
  "सेव करो",
  "అవును",
  "సరే",
  "ఓకే",
  "సేవ్ చేయి",
]);

const CANCEL_WORDS = new Set([
  "no",
  "nope",
  "cancel",
  "stop",
  "discard",
  "nahi",
  "na",
  "venda",
  "venam",
  "voddu",
  "illai",
  // Native script
  "இல்லை",
  "வேண்டாம்",
  "வேணாம்",
  "ரத்து",
  "नहीं",
  "रद्द करो",
  "మట్టుకో",
  "కాదు",
  "వద్దు",
  "రద్దు",
]);

function normalizeSpeech(input: string): string {
  return input
    .normalize("NFC")
    .toLowerCase()
    .replace(/[^\p{L}\p{M}\p{N}\s]/gu, " ")
    .replace(/\s+/g, " ")
    .trim();
}

export function isSleepCommand(transcript: string): boolean {
  const cleaned = normalizeSpeech(transcript);
  if (!cleaned) return false;
  return SLEEP_PHRASES.some(
    (phrase) =>
      cleaned === phrase ||
      cleaned.startsWith(`${phrase} `) ||
      cleaned.endsWith(` ${phrase}`),
  );
}

export function parseWakeWord(transcript: string): {
  matched: boolean;
  wakeWord: string | null;
  remainder: string;
} {
  const original = transcript.normalize("NFC");
  const tokens = [...original.matchAll(/[\p{L}\p{M}\p{N}]+/gu)];
  for (let i = 0; i < tokens.length && tokens[i].index <= 18; i++) {
    for (const wake of WAKE_WORDS_BY_LENGTH) {
      const words = normalizeSpeech(wake).split(" ");
      if (words.every((word, offset) => tokens[i + offset]?.[0].toLowerCase() === word)) {
        const last = tokens[i + words.length - 1];
        return {
          matched: true,
          wakeWord: wake,
          remainder: original.slice(last.index + last[0].length).replace(/^(?:[\s,;:!?।]|\.(?!\d))+/u, "").trim(),
        };
      }
    }
  }

  return { matched: false, wakeWord: null, remainder: original.trim() };
}

const WAKE_WORDS_BY_LENGTH = [...WAKE_WORDS].sort((a, b) => b.length - a.length);

export function parseVoiceConfirmation(
  transcript: string,
): "confirm" | "cancel" | null {
  const cleaned = normalizeSpeech(transcript);
  if (!cleaned) return null;
  if (CONFIRM_WORDS.has(cleaned)) return "confirm";
  if (CANCEL_WORDS.has(cleaned)) return "cancel";
  if (cleaned === "சரி சேமி" || cleaned === "हाँ ठीक है") return "confirm";
  return null;
}

const REPEAT_PHRASES = new Set([
  "repeat", "repeat that", "say that again", "repeat last reply",
  "marubadi sollu", "marubadiyum sollu", "மறுபடியும் சொல்லு", "மீண்டும் சொல்லுங்கள்",
  "phir se bolo", "फिर से बोलो", "malli cheppu", "మళ్ళీ చెప్పు", "మళ్లీ చెప్పు",
]);

/** Match the full utterance so a product name or clarification isn't swallowed. */
export function isRepeatCommand(transcript: string): boolean {
  return REPEAT_PHRASES.has(normalizeSpeech(transcript));
}

export function isStopCommand(transcript: string): boolean {
  return isSleepCommand(transcript);
}

/**
 * Local screen-navigation fallback. The backend returns a `navigate` field,
 * but a short spoken command should still switch screens if the model is
 * unavailable or misclassifies it.
 */
const SCREEN_WORDS: Array<[string, string]> = [
  ["inventory", "Inventory"],
  ["stock screen", "Inventory"],
  ["products screen", "Inventory"],
  ["khata", "Khata"],
  ["ledger", "Khata"],
  ["accounts", "Khata"],
  ["reports", "Reports"],
  ["report screen", "Reports"],
  ["expenses", "Expenses"],
  ["expense screen", "Expenses"],
  ["alerts", "Alerts"],
  ["settings", "Settings"],
  ["voice screen", "Voice"],
  ["assistant screen", "Voice"],
  ["home", "Home"],
  ["dashboard", "Home"],
];

export function parseScreenCommand(transcript: string): string | null {
  const cleaned = normalizeSpeech(transcript);
  if (!cleaned) return null;
  const verbs = ["open", "go to", "goto", "take me to", "switch to", "navigate to", "launch"];
  if (!verbs.some((verb) => cleaned.includes(verb))) return null;
  for (const [word, screen] of SCREEN_WORDS) {
    if (cleaned.includes(word)) return screen;
  }
  return null;
}

export function isHelpRequest(transcript: string): boolean {
  const cleaned = normalizeSpeech(transcript);
  return (
    cleaned === "help" ||
    cleaned === "commands" ||
    cleaned.includes("what can you do") ||
    cleaned.includes("what can i say")
  );
}
