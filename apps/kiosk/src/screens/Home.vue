<script setup>
import { computed, onMounted, ref } from "vue";
import Icon from "@mycollection/shared/Icon.vue";
import Caption from "../components/Caption.vue";
import HintBar from "../components/HintBar.vue";
import { useAction } from "../composables/useAction";
import { facetList } from "../lib";

/* Inicio: selector de "sistemas" (estilo Recalbox) */
const props = defineProps({ cat: { type: Object, required: true }, go: { type: Object, required: true } });
const go = props.go;
const stats = computed(() => {
  const items = props.cat.items;
  return {
    owned: items.reduce((a, i) => a + (i.owned_count || 0), 0),
    single: items.filter((i) => i.is_single_volume).length,
    unfinished: items.filter((i) => i._progress < 1).length,
    authors: facetList(items, "author").length,
    publishers: facetList(items, "publisher").length,
    formats: facetList(items, "format").length,
  };
});
const tiles = computed(() => [
  { id: "all", label: "Mi colección", sub: `${props.cat.items.length} colecciones · ${stats.value.owned} cómics`, icon: "book", tone: "yellow", run: () => go.push({ screen: "shelf", title: "Mi colección" }) },
  { id: "search", label: "Buscar", sub: "título, autor, personaje…", icon: "search", tone: "blue", run: () => go.push({ screen: "shelf", title: "Buscar", search: true }) },
  { id: "today", label: "Hoy toca", sub: "sugerencias al azar", icon: "dice", tone: "red", run: () => go.push({ screen: "today" }) },
  { id: "authors", label: "Autores", sub: `${stats.value.authors} nombres`, icon: "user", tone: "green", run: () => go.push({ screen: "facets", kind: "author", title: "Autores" }) },
  { id: "publishers", label: "Editoriales", sub: `${stats.value.publishers} sellos`, icon: "building", tone: "purple", run: () => go.push({ screen: "facets", kind: "publisher", title: "Editoriales" }) },
  { id: "formats", label: "Formatos", sub: `${stats.value.formats} tipos`, icon: "grid", tone: "orange", run: () => go.push({ screen: "facets", kind: "format", title: "Formatos" }) },
  { id: "single", label: "Tomos únicos", sub: `${stats.value.single} para leer del tirón`, icon: "star", tone: "blue", run: () => go.push({ screen: "shelf", title: "Tomos únicos", type: "single" }) },
  { id: "unfinished", label: "Por completar", sub: `${stats.value.unfinished} colecciones`, icon: "clock", tone: "red", run: () => go.push({ screen: "shelf", title: "Por completar", type: "incomplete", sort: "progress" }) },
  { id: "assistant", label: "Asistente", sub: "pregúntale lo que quieras", icon: "chat", tone: "green", run: () => go.push({ screen: "assistant" }) },
]);
const root = ref(null);
onMounted(() => root.value?.querySelector("[data-nav]")?.focus({ preventScroll: true }));
useAction("search", () => tiles.value[1].run());
useAction("random", () => tiles.value[2].run());
const center = (e) => e.currentTarget.scrollIntoView?.({ inline: "center", block: "nearest", behavior: "smooth" });
</script>

<template>
  <section ref="root" class="screen home" data-nav-root aria-label="Inicio">
    <div class="home__title"><Caption tone="yellow" :tilt="-2" as="h1">Mi Comicteca</Caption></div>
    <ul class="tiles">
      <li v-for="t in tiles" :key="t.id">
        <button data-nav :class="`tile tile--${t.tone}`" @click="t.run" @focus="center">
          <Icon :name="t.icon" :size="72" />
          <span class="tile__label">{{ t.label }}</span>
          <span class="tile__sub">{{ t.sub }}</span>
        </button>
      </li>
    </ul>
    <HintBar :can-back="false" />
  </section>
</template>
