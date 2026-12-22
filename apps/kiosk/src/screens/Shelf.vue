<script setup>
import { computed, onMounted, ref, watch } from "vue";
import Icon from "@mycollection/shared/Icon.vue";
import { didYouMean, highlight, search } from "@mycollection/shared/search";
import Caption from "../components/Caption.vue";
import Card from "../components/Card.vue";
import HintBar from "../components/HintBar.vue";
import TopBar from "../components/TopBar.vue";
import { useAction } from "../composables/useAction";
import { useDebounced } from "../composables/useDebounced";
import { useSpeech } from "../composables/useSpeech";
import { letterOf, similarTo } from "../lib";

/* Estantería: portadas + búsqueda */
const PAGE = 90;
// En pantallas estrechas la ayuda de operadores se corta: solo lo básico.
const NARROW = window.matchMedia?.("(max-width: 900px)").matches;
const HINT = NARROW ? "Título, autor…" : `Título, autor, personaje…  (autor:Miller · "la liga" · -marvel)`;
const CHIPS_TYPE = [["all", "Todo"], ["single", "Tomos únicos"], ["multi", "Colecciones"], ["incomplete", "Incompletas"]];
const CHIPS_SORT = [["az", "A–Z"], ["random", "Al azar"], ["progress", "Menos completas"]];

const props = defineProps({ params: { type: Object, required: true }, cat: { type: Object, required: true }, go: { type: Object, required: true } });
const text = ref(props.params.query || "");
const type = ref(props.params.type || "all");
const sort = ref(props.params.sort || (props.params.similarTo ? "similar" : "az"));
const seed = ref(1);
const limit = ref(PAGE);
const cur = ref(null);
const input = ref(null);
const grid = ref(null);
const query = useDebounced(text, 120);
const { supported, listening, start: startSpeech } = useSpeech((t) => { text.value = t; });

function mulberry(a) { return () => { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }

const state = computed(() => (query.value.trim() ? search(props.cat.index, query.value) : { results: null, terms: [] }));
const base = computed(() => {
  const src = props.params.similarTo && props.cat.byId.get(props.params.similarTo);
  return src ? similarTo(src, props.cat.items, 60) : props.cat.items;
});
const list = computed(() => {
  const st = state.value;
  let l = base.value.filter((it) => {
    if (st.results && !st.results.has(it.id)) return false;
    if (type.value === "single") return it.is_single_volume;
    if (type.value === "multi") return !it.is_single_volume;
    if (type.value === "incomplete") return it._progress < 1;
    return true;
  });
  if (sort.value === "random") { const r = mulberry(seed.value); l = l.map((x) => [r(), x]).sort((a, b) => a[0] - b[0]).map((p) => p[1]); }
  else if (sort.value === "progress") l = [...l].sort((a, b) => a._progress - b._progress || a._title.localeCompare(b._title, "es"));
  else if (sort.value === "similar") { /* orden de similitud */ }
  else if (st.results) l = [...l].sort((a, b) => st.results.get(b.id).score - st.results.get(a.id).score || a._title.length - b._title.length);
  else l = [...l].sort((a, b) => a._title.localeCompare(b._title, "es"));
  return l;
});
const suggestion = computed(() => (query.value.trim() && !list.value.length ? didYouMean(props.cat.index, query.value) : null));
const letters = computed(() => (sort.value === "az" && !state.value.results && !props.params.similarTo ? [...new Set(list.value.map((i) => letterOf(i._title)))] : []));
const shown = computed(() => list.value.slice(0, limit.value));
const title = computed(() => (cur.value ? highlight(cur.value._title, state.value.terms) : []));
const meta = computed(() => (cur.value ? [cur.value.authors.slice(0, 3).join(", "), cur.value.publisher, cur.value.format_edition || cur.value.format_hint].filter(Boolean).join(" · ") : ""));

watch([query, type, sort], () => { limit.value = PAGE; });
onMounted(() => {
  if (props.params.search) input.value?.focus();
  else grid.value?.querySelector("[data-nav]")?.focus({ preventScroll: true });
});
useAction("search", () => input.value?.focus());

function jump(letter) {
  const idx = list.value.findIndex((i) => letterOf(i._title) === letter);
  if (idx < 0) return;
  if (idx >= limit.value) limit.value = idx + PAGE;
  setTimeout(() => { const el = grid.value?.querySelectorAll(".card")[idx]; el?.focus(); el?.scrollIntoView?.({ block: "center" }); }, 0);
}
function step(d) {
  if (!letters.value.length || !cur.value) return;
  const i = letters.value.indexOf(letterOf(cur.value._title));
  const n = letters.value[Math.max(0, Math.min(letters.value.length - 1, i + d))];
  if (n) jump(n);
}
useAction("pageprev", () => step(-1));
useAction("pagenext", () => step(1));

const missing = (it) => (it.edition_issues_count > 1 ? `${it.owned_count}/${it.edition_issues_count}` : null);
function submit() { input.value?.blur(); grid.value?.querySelector("[data-nav]")?.focus(); }
function clear() { text.value = ""; input.value?.focus(); }
function pickSort(v) { sort.value = v; if (v === "random") seed.value++; }
</script>

<template>
  <section class="screen shelf" data-nav-root :aria-label="params.title">
    <TopBar :title="params.title" :on-back="go.pop" tone="blue">
      <template #right><span class="count" aria-live="polite">{{ list.length }}{{ " " }}<span class="count__word">{{ list.length === 1 ? "resultado" : "resultados" }}</span></span></template>
    </TopBar>
    <form class="searchbar" role="search" @submit.prevent="submit">
      <Icon name="search" :size="22" />
      <input ref="input" v-model="text" data-nav type="search" enterkeyhint="search" autocomplete="off" spellcheck="false"
        aria-label="Buscar" :placeholder="HINT" />
      <button v-if="text" type="button" data-nav class="searchbar__x" aria-label="Borrar" @click="clear"><Icon name="x" :size="20" /></button>
      <button v-if="supported" type="button" data-nav :class="['searchbar__x', { 'is-on': listening }]" aria-label="Buscar por voz" @click="startSpeech"><Icon name="mic" :size="20" /></button>
    </form>
    <div class="chips" role="group" aria-label="Filtros">
      <button v-for="[v, l] in CHIPS_TYPE" :key="v" data-nav :class="['chip', { 'is-on': type === v }]" :aria-pressed="type === v" @click="type = v">{{ l }}</button>
      <span class="chips__sep" aria-hidden="true" />
      <button v-for="[v, l] in CHIPS_SORT" :key="v" data-nav :class="['chip', 'chip--alt', { 'is-on': sort === v }]" :aria-pressed="sort === v" @click="pickSort(v)">{{ l }}</button>
    </div>

    <div class="shelf__body">
      <div ref="grid" class="grid">
        <Card v-for="it in shown" :key="it.id" :item="it" :pill="missing(it)" @open="go.open" @focus="cur = $event" />
        <button v-if="list.length > limit" data-nav class="card card--more" @click="limit += PAGE">Ver {{ Math.min(PAGE, list.length - limit) }} más…</button>
        <div v-if="!list.length" class="empty">
          <Caption tone="red" as="p">¡Nada por aquí!</Caption>
          <button v-if="suggestion" data-nav class="btn" @click="text = suggestion">¿Quisiste decir «{{ suggestion }}»?</button>
          <p v-else>Prueba con otra palabra o quita filtros.</p>
        </div>
      </div>
      <nav v-if="letters.length > 1" class="letters" aria-label="Saltar a letra">
        <button v-for="l in letters" :key="l" data-nav :class="cur && letterOf(cur._title) === l ? 'is-on' : ''" @click="jump(l)">{{ l }}</button>
      </nav>
    </div>

    <footer class="info" aria-live="polite">
      <template v-if="cur">
        <strong class="info__t"><template v-for="(c, i) in title" :key="i"><mark v-if="c.hit">{{ c.t }}</mark><template v-else>{{ c.t }}</template></template></strong>
        <span>{{ meta }}</span>
      </template>
      <span v-else>Elige una portada</span>
    </footer>
    <HintBar />
  </section>
</template>
