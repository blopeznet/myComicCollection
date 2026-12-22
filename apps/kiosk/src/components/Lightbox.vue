<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue";
import Icon from "@mycollection/shared/Icon.vue";
import SecureImg from "./SecureImg.vue";
import Caption from "./Caption.vue";
import { useAction } from "../composables/useAction";
import { useBack } from "../composables/useBack";

const props = defineProps({ issues: { type: Array, required: true }, start: { type: Number, default: 0 }, title: String });
const emit = defineEmits(["close"]);
const i = ref(props.start);
const go = (d) => { i.value = Math.max(0, Math.min(props.issues.length - 1, i.value + d)); };
const close = () => emit("close");
useBack(close);
useAction("pageprev", () => go(-1));
useAction("pagenext", () => go(1));

// Deslizar pasa de portada.
let x0 = null;
const touchStart = (e) => { x0 = e.touches.length === 1 ? e.touches[0].clientX : null; };
const touchEnd = (e) => { const dx = x0 === null ? 0 : e.changedTouches[0].clientX - x0; if (Math.abs(dx) > 50) go(dx < 0 ? 1 : -1); x0 = null; };
const closeBtn = ref(null);
const k = (e) => { if (e.key === "ArrowLeft") { go(-1); e.stopImmediatePropagation(); } else if (e.key === "ArrowRight") { go(1); e.stopImmediatePropagation(); } };
onMounted(() => { closeBtn.value?.focus(); window.addEventListener("keydown", k, true); });
onBeforeUnmount(() => window.removeEventListener("keydown", k, true));
</script>

<template>
  <div class="lightbox" data-nav-root role="dialog" aria-modal="true" :aria-label="`Portadas de ${title}`" @click="close" @touchstart.passive="touchStart" @touchend.passive="touchEnd">
    <button ref="closeBtn" data-nav class="lightbox__x" aria-label="Cerrar" @click="close"><Icon name="x" :size="28" /></button>
    <button data-nav class="lightbox__nav lightbox__nav--l" :disabled="i === 0" aria-label="Anterior" @click.stop="go(-1)"><Icon name="chevronLeft" :size="36" /></button>
    <figure @click.stop>
      <SecureImg :key="i" :src="issues[i].local_path || issues[i].cover_url" :alt="`${title} ${issues[i].issue_number || ''}`" />
      <figcaption><Caption tone="yellow" as="span">{{ issues[i].issue_number }}{{ issues[i].issue_title ? ` · ${issues[i].issue_title}` : "" }}</Caption><small>{{ i + 1 }} / {{ issues.length }}</small></figcaption>
    </figure>
    <button data-nav class="lightbox__nav lightbox__nav--r" :disabled="i === issues.length - 1" aria-label="Siguiente" @click.stop="go(1)"><Icon name="chevronRight" :size="36" /></button>
  </div>
</template>
