<script setup>
import { inject, onBeforeUnmount, onMounted, ref, watch } from "vue";

// Portada cifrada: se descarga y descifra solo al acercarse a la pantalla.
const props = defineProps({ src: String, alt: { type: String, default: "" } });
const emit = defineEmits(["fail"]);
const library = inject("library");
const el = ref(null);
const url = ref();
let visible = false;
let observer;

async function load() {
  const path = props.src;
  if (!visible || !path) return;
  try {
    const out = await library.value.url(path);
    if (path === props.src) url.value = out;
  } catch (e) { emit("fail", e); }
}
const show = () => { visible = true; observer?.disconnect(); load(); };
onMounted(() => {
  if (typeof IntersectionObserver === "undefined") return show();
  observer = new IntersectionObserver((entries) => { if (entries.some((e) => e.isIntersecting)) show(); }, { rootMargin: "300px" });
  observer.observe(el.value);
});
onBeforeUnmount(() => observer?.disconnect());
watch(() => props.src, () => { url.value = undefined; load(); });
</script>

<template>
  <img ref="el" :src="url" :alt="alt" decoding="async" @error="url && emit('fail', $event)" />
</template>
