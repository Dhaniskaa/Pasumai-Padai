// Speech abstraction. Order of preference:
//   1. Capacitor native plugins (Android): @capacitor-community/speech-recognition, @capacitor-community/text-to-speech
//   2. Browser Web Speech API (Chrome desktop/Android browser)
//   3. Text only (caller shows the typed fallback)
// A cloud speech API can be added as another provider here without touching the screens.
const LOCALE = { ta: "ta-IN", en: "en-IN" };
const plugins = () => window.Capacitor?.Plugins || {};
const native = () => Boolean(window.Capacitor?.isNativePlatform?.());
const WebSR = window.SpeechRecognition || window.webkitSpeechRecognition;

let webRec = null;

export async function canListen() {
  if (native() && plugins().SpeechRecognition) {
    try { return (await plugins().SpeechRecognition.available()).available; } catch { return false; }
  }
  return Boolean(WebSR);
}

export async function listen(lang) {
  const locale = LOCALE[lang] || "en-IN";
  if (native() && plugins().SpeechRecognition) {
    const SR = plugins().SpeechRecognition;
    const perm = await SR.requestPermissions();
    if (perm.speechRecognition !== "granted") throw new Error("mic-denied");
    const res = await SR.start({ language: locale, maxResults: 1, partialResults: false, popup: false });
    return (res.matches || [])[0] || "";
  }
  if (!WebSR) throw new Error("no-stt");
  return new Promise((resolve, reject) => {
    webRec = new WebSR();
    webRec.lang = locale;
    webRec.interimResults = false;
    webRec.maxAlternatives = 1;
    let said = "";
    webRec.onresult = (e) => { said = e.results[0][0].transcript; };
    webRec.onerror = (e) => reject(new Error(e.error === "not-allowed" ? "mic-denied" : e.error));
    webRec.onend = () => resolve(said);
    webRec.start();
  });
}

export async function stopListening() {
  if (native() && plugins().SpeechRecognition) { try { await plugins().SpeechRecognition.stop(); } catch { /* not listening */ } }
  webRec?.stop();
}

async function nativeTtsSupports(locale) {
  try {
    const { languages } = await plugins().TextToSpeech.getSupportedLanguages();
    return languages.some((l) => l.toLowerCase().startsWith(locale.slice(0, 2)));
  } catch { return false; }
}

// Resolves true when spoken, false when this device has no voice for the language.
export async function speak(text, lang) {
  const locale = LOCALE[lang] || "en-IN";
  const clean = text.replace(/[•*#_]/g, " ");
  if (native() && plugins().TextToSpeech) {
    if (!(await nativeTtsSupports(locale))) return false;
    await plugins().TextToSpeech.speak({ text: clean, lang: locale, rate: 0.9, pitch: 1.0, volume: 1.0 });
    return true;
  }
  if (!("speechSynthesis" in window)) return false;
  const voices = await new Promise((r) => {
    const v = speechSynthesis.getVoices();
    if (v.length) return r(v);
    speechSynthesis.onvoiceschanged = () => r(speechSynthesis.getVoices());
    setTimeout(() => r(speechSynthesis.getVoices()), 800);
  });
  const voice = voices.find((v) => v.lang === locale) || voices.find((v) => v.lang.startsWith(lang));
  if (!voice) return false;
  speechSynthesis.cancel();
  return new Promise((resolve) => {
    const u = new SpeechSynthesisUtterance(clean);
    u.voice = voice; u.lang = voice.lang; u.rate = 0.95;
    u.onend = () => resolve(true);
    u.onerror = () => resolve(false);
    speechSynthesis.speak(u);
  });
}

export async function stopSpeaking() {
  if (native() && plugins().TextToSpeech) { try { await plugins().TextToSpeech.stop(); } catch { /* idle */ } }
  if ("speechSynthesis" in window) speechSynthesis.cancel();
}
