<script setup>
import { computed, onMounted, ref } from "vue";
import Icon from "@mycollection/shared/Icon.vue";
import { norm } from "@mycollection/shared/search";
import HintBar from "../components/HintBar.vue";
import TopBar from "../components/TopBar.vue";
import { useAction } from "../composables/useAction";
import { facetList, queryFor } from "../lib";

/* Autores / editoriales / formatos */
const props = defineProps({ params: { type: Object, required: true }, cat: { type: Object, required: true }, go: { type: Object, required: true } });
const all = computed(() => facetList(props.cat.items, props.params.kind));
const text = ref("");
const list = computed(() => {
  const t = norm(text.value.trim());
  return t ? all.value.filter((f) => norm(f.name).includes(t)) : all.value;
});
const first = ref(null);
const filter = ref(null);
onMounted(() => first.value?.querySelector("[data-nav]")?.focus({ preventScroll: true }));
useAction("search", () => filter.value?.focus());
function submit() { document.activeElement?.blur(); first.value?.querySelector("[data-nav]")?.focus(); }
const open = (f) => props.go.push({ screen: "shelf", title: f.name, query: queryFor[props.params.kind](f.name) });
</script>

<template>
  <section class="screen facets" data-nav-root :aria-label="params.title">
    <TopBar :title="params.title" :on-back="go.pop" tone="green"><template #right><span class="count">{{ list.length }}</span></template></TopBar>
    <form class="searchbar" role="search" @submit.prevent="submit">
      <Icon name="search" :size="22" />
      <input id="facet-filter" ref="filter" v-model="text" data-nav type="search" autocomplete="off" aria-label="Filtrar lista" placeholder="Filtrar…" />
    </form>
    <ul ref="first" class="facets__list">
      <li v-for="f in list" :key="f.name">
        <button data-nav class="facet" @click="open(f)"><span>{{ f.name }}</span><b>{{ f.count }}</b></button>
      </li>
      <li v-if="!list.length" class="empty"><p>Sin coincidencias.</p></li>
    </ul>
    <HintBar />
  </section>
</template>
