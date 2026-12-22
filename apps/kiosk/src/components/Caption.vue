<script setup>
defineProps({
  tone: { type: String, default: "yellow" },
  tilt: { type: Number, default: -1.2 },
  as: { type: String, default: "h2" },
});
</script>

<template>
  <component :is="as" :class="`caption caption--${tone}`" :style="{ '--tilt': `${tilt}deg` }"><slot /></component>
</template>
