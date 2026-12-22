import { ref } from "vue";

const STOP = new Set(["tengo", "tienes", "cual", "cuales", "como", "para", "donde", "quiero", "dame", "recomiendame", "colecciones", "comics", "algun", "alguna", "hoy", "leer", "mas", "tienen"]);
const GREETING = { from: "bot", local: true, text: "¡Hola! Pregúntame por tu colección: busco por autor, personaje o título, y te sugiero qué leer." };

/** Asistente 100 % local (sin servidor ni IA): puntúa la búsqueda por palabras clave de la pregunta. */
export function useAssistant(cat, searchFn) {
  const messages = ref([GREETING]);
  const busy = ref(false);
  const push = (m) => messages.value.push(m);

  function localMatches(q) {
    const words = q.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").split(/\W+/).filter((w) => w.length > 3 && !STOP.has(w));
    const score = new Map();
    for (const w of words) for (const [id, r] of searchFn(w).results ?? []) score.set(id, (score.get(id) || 0) + r.score);
    return [...score.entries()].sort((a, b) => b[1] - a[1]).slice(0, 5).map(([id]) => cat.byId.get(id)).filter(Boolean);
  }

  function ask(query) {
    const q = query.trim();
    if (!q || busy.value) return;
    push({ from: "user", text: q });
    busy.value = true;
    const m = localMatches(q);
    push({ from: "bot", local: true, text: m.length ? "Esto es lo que encontré:" : `No encontré nada. Tienes ${cat.items.length} entradas.`, items: m });
    busy.value = false;
  }

  return { messages, busy, ask };
}
