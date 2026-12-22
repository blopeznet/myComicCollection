<script setup>
import { computed, inject, onBeforeUnmount, onMounted, ref, watch } from "vue";
import Caption from "../components/Caption.vue";
import Cover from "../components/Cover.vue";
import { hasCover, pickRandom } from "../lib";

/* Salvapantallas */
const props = defineProps({ items: { type: Array, required: true } });
defineEmits(["exit"]);
const pool = props.items.filter(hasCover);
const order = pickRandom(pool, Math.min(pool.length, 40));
const n = ref(0);
let t;
onMounted(() => { t = setInterval(() => { n.value = (n.value + 1) % Math.max(order.length, 1); }, 7000); });
onBeforeUnmount(() => clearInterval(t));
const it = computed(() => order[n.value]);
const library = inject("library");
const bg = ref(null);
watch(it, async (i) => {
  if (!i) return;
  const url = await library.value.url(i.large_path || i.medium_path || i.thumb_path).catch(() => null);
  if (i === it.value) bg.value = url && { backgroundImage: `url(${url})` };
}, { immediate: true });
</script>

<template>
  <div v-if="!it" class="saver" data-nav-root @click="$emit('exit')" />
  <div v-else class="saver" data-nav-root role="presentation" @click="$emit('exit')">
    <div :key="`b${it.id}`" class="saver__bg" :style="bg" />
    <figure :key="it.id" class="saver__fig">
      <Cover :item="it" size="large_path" />
      <figcaption><Caption tone="yellow" as="span">{{ it._title }}</Caption><span v-if="it.authors[0]" class="saver__au">{{ it.authors.slice(0, 2).join(", ") }}</span></figcaption>
    </figure>
  </div>
</template>
