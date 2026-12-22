<script setup>
import Cover from "./Cover.vue";

/** Tarjeta de portada (botón con foco espacial). */
defineProps({ item: { type: Object, required: true }, pill: String });
defineEmits(["open", "focus"]);
</script>

<template>
  <button data-nav class="card" :aria-label="item._title" @click="$emit('open', item)" @focus="$emit('focus', item)" @mouseenter="$emit('focus', item)">
    <Cover :item="item" />
    <span v-if="pill" class="card__pill">{{ pill }}</span>
    <span class="card__title">{{ item._title }}</span>
  </button>
</template>
