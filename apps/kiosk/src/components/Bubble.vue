<script setup>
defineProps({ tail: { type: String, default: "left" } });
</script>

<template>
  <div :class="`bubble bubble--${tail}`"><slot /></div>
</template>
