<script setup>
import { computed, onMounted, ref, watch } from "vue";
import Icon from "@mycollection/shared/Icon.vue";
import Cover from "../components/Cover.vue";
import HintBar from "../components/HintBar.vue";
import TopBar from "../components/TopBar.vue";
import { useAction } from "../composables/useAction";
import { pickRandom, TODAY_MODES } from "../lib";

/* Hoy toca */
const props = defineProps({ cat: { type: Object, required: true }, go: { type: Object, required: true } });
const mode = ref("any");
const round = ref(0);
const TILTS = [-1.5, 1, -0.6];
const pool = computed(() => { const m = TODAY_MODES.find((x) => x.id === mode.value); return props.cat.items.filter((i) => m.pool(i)); });
const picks = computed(() => { round.value; return pickRandom(pool.value, 3); }); // eslint-disable-line no-unused-expressions
const first = ref(null);
const focusFirst = () => first.value?.querySelector("[data-nav]")?.focus({ preventScroll: true });
onMounted(focusFirst);
watch([round, mode], focusFirst, { flush: "post" });
useAction("random", () => { round.value++; });
</script>

<template>
  <section class="screen today" data-nav-root aria-label="Hoy toca">
    <TopBar title="Hoy toca…" :on-back="go.pop" tone="red" />
    <div class="chips" role="group" aria-label="Tipo de lectura">
      <button v-for="m in TODAY_MODES" :key="m.id" data-nav :class="['chip', { 'is-on': mode === m.id }]" :aria-pressed="mode === m.id" @click="mode = m.id">{{ m.label }}</button>
    </div>
    <div :key="round" ref="first" class="triptych">
      <button v-for="(it, n) in picks" :key="it.id" data-nav class="panel" :style="{ '--n': n, '--tilt': `${TILTS[n]}deg` }" :aria-label="it._title" @click="go.open(it)">
        <Cover :item="it" size="large_path" />
        <span class="panel__cap">{{ it._title }}</span>
        <span class="panel__sub">{{ it.authors.slice(0, 2).join(", ") }}</span>
      </button>
      <div v-if="!picks.length" class="empty"><p>No hay nada que encaje con este modo.</p></div>
    </div>
    <button data-nav class="btn btn--big" @click="round++"><Icon name="dice" :size="26" /> ¡Otra tirada!</button>
    <HintBar />
  </section>
</template>
