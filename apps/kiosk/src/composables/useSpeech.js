import { ref } from "vue";

/** Dictado por voz (Web Speech API) si el navegador lo ofrece. */
export function useSpeech(onText) {
  const Rec = typeof window !== "undefined" ? window.SpeechRecognition || window.webkitSpeechRecognition : null;
  const listening = ref(false);
  function start() {
    if (!Rec) return;
    const r = new Rec();
    r.lang = "es-ES";
    r.interimResults = false;
    r.onresult = (e) => onText(e.results[0][0].transcript);
    r.onend = () => { listening.value = false; };
    r.onerror = () => { listening.value = false; };
    listening.value = true;
    r.start();
  }
  return { supported: !!Rec, listening, start };
}
