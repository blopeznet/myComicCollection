<script setup>
import { computed, ref } from "vue";
import SecureImg from "./SecureImg.vue";
import { coverOf } from "@mycollection/shared/collection";
import { hue } from "../lib";

/** Portada con respaldo (viñeta de color con las iniciales). */
const props = defineProps({ item: { type: Object, required: true }, size: { type: String, default: "medium_path" } });
const failed = ref(false);
const src = computed(() => coverOf(props.item, props.size));
</script>

<template>
  <span v-if="!src || failed" class="cover cover--ph" :style="{ '--h': hue(item._title) }" aria-hidden="true">{{ item._title.slice(0, 2) }}</span>
  <SecureImg v-else class="cover" :src="src" alt="" @fail="failed = true" />
</template>
