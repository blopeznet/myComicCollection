<script setup>
import Icon from "@mycollection/shared/Icon.vue";
import Caption from "./Caption.vue";

defineProps({ title: String, tone: String, onBack: Function });
</script>

<template>
  <header class="top">
    <button v-if="onBack" data-nav class="top__back" aria-label="Volver" @click="onBack"><Icon name="chevronLeft" :size="26" /></button>
    <Caption :tone="tone">{{ title }}</Caption>
    <div class="top__right"><slot name="right" /></div>
  </header>
</template>
