<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue";

const props = defineProps({ ready: { type: Boolean, default: true } });
const emit = defineEmits(["start"]);
const btn = ref(null);
let pad;
const k = (e) => { if (e.key === "Enter" || e.key === " ") return; if (!e.ctrlKey && !e.metaKey && e.key.length <= 12) emit("start"); };

onMounted(() => {
  btn.value?.focus();
  pad = setInterval(() => { for (const g of navigator.getGamepads?.() || []) if (g?.buttons.some((b) => b.pressed)) emit("start"); }, 150);
  window.addEventListener("keydown", k);
});
onBeforeUnmount(() => { window.removeEventListener("keydown", k); clearInterval(pad); });
</script>

<template>
  <main class="kiosk title" data-nav-root>
    <div class="title__burst" aria-hidden="true" />
    <h1 class="title__logo"><span>MI</span> COMICTECA</h1>
    <p class="title__sub">Tu colección, en cualquier pantalla</p>
    <button ref="btn" data-nav class="title__start" :disabled="!props.ready" @click="emit('start')">{{ props.ready ? "PULSA START" : "…" }}</button>
  </main>
</template>
