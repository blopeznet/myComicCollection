<script setup>
import { handle } from "../input";

/** Barra de botones tipo mando (también táctil). */
defineProps({ canBack: { type: Boolean, default: true } });
</script>

<template>
  <nav class="hints" aria-label="Controles">
    <button class="hint" tabindex="-1" aria-label="Elegir" @click="handle('select')"><span class="pad pad--green" aria-hidden="true">A</span>Elegir</button>
    <button v-if="canBack" class="hint" tabindex="-1" aria-label="Volver" @click="handle('back')"><span class="pad pad--red" aria-hidden="true">B</span>Volver</button>
    <button class="hint" tabindex="-1" aria-label="Sorpresa" @click="handle('random')"><span class="pad pad--blue" aria-hidden="true">X</span>Sorpresa</button>
    <button class="hint" tabindex="-1" aria-label="Buscar" @click="handle('search')"><span class="pad pad--yellow" aria-hidden="true">Y</span>Buscar</button>
  </nav>
</template>
