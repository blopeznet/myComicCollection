<script setup>
import { computed, onBeforeUnmount, onMounted, provide, ref, shallowRef } from "vue";
import Icon from "@mycollection/shared/Icon.vue";
import Caption from "./components/Caption.vue";
import Login from "./components/Login.vue";
import TitleScreen from "./components/TitleScreen.vue";
import { onKeyDown, pushBack, startGamepad } from "./input";
import { useAction } from "./composables/useAction";
import { useCatalog } from "./composables/useCatalog";
import { useScreens } from "./composables/useScreens";
import { toggleFullscreen, useWakeLock } from "./composables/useWakeLock";
import Assistant from "./screens/Assistant.vue";
import Detail from "./screens/Detail.vue";
import Facets from "./screens/Facets.vue";
import Home from "./screens/Home.vue";
import Saver from "./screens/Saver.vue";
import Shelf from "./screens/Shelf.vue";
import Today from "./screens/Today.vue";

const props = defineProps({ idleMs: { type: Number, default: 3 * 60 * 1000 } });
const started = ref(false);
const library = shallowRef(null);
provide("library", library);
const cat = useCatalog(library);
// Salir: recargar borra las claves y las portadas descifradas de la memoria.
const logout = () => window.location.reload();
const screens = useScreens({ screen: "home" });
const saver = ref(false);
let last = Date.now();
let stopPad, tick, offBack;

const act = () => { last = Date.now(); if (saver.value) saver.value = false; };
useWakeLock();
onMounted(() => {
  window.addEventListener("keydown", onKeyDown);
  document.addEventListener("contextmenu", block);
  document.addEventListener("dragstart", block);
  stopPad = startGamepad();
  window.addEventListener("kiosk:activity", act);
  window.addEventListener("pointerdown", act);
  tick = setInterval(() => { if (Date.now() - last > props.idleMs && !saver.value) { screens.home(); saver.value = true; } }, 5000);
  offBack = pushBack(() => screens.pop());
});
onBeforeUnmount(() => {
  window.removeEventListener("keydown", onKeyDown);
  document.removeEventListener("contextmenu", block);
  document.removeEventListener("dragstart", block);
  stopPad?.();
  window.removeEventListener("kiosk:activity", act);
  window.removeEventListener("pointerdown", act);
  clearInterval(tick);
  offBack?.();
});
useAction("home", () => screens.home());

const go = { push: screens.push, pop: screens.pop, home: screens.home, open: (item) => screens.push({ screen: "detail", id: item.id }) };
const top = screens.top;
const depth = screens.depth;
const detailItem = computed(() => (top.value.screen === "detail" ? cat.byId.get(top.value.id) : null));
// Modo kiosco: sin menú contextual ni arrastre (salvo en campos de texto).
const block = (e) => { if (!e.target.closest?.("input, textarea")) e.preventDefault(); };
const exitSaver = () => { last = Date.now(); saver.value = false; };
</script>

<template>
  <Login v-if="!library" @open="library = $event" />
  <TitleScreen v-else-if="!started" ready @start="started = true" />
  <div v-else class="kiosk">
    <div class="kiosk__tools">
      <button class="tool" aria-label="Salir" title="Salir" @click="logout"><Icon name="x" :size="18" /></button>
      <button class="tool" aria-label="Pantalla completa" title="Pantalla completa" @click="toggleFullscreen"><Icon name="expand" :size="18" /></button>
    </div>
    <div v-if="cat.loading && !cat.items.length" class="boot" role="status" aria-busy="true">Cargando viñetas…</div>
    <div v-else-if="cat.error" class="boot">
      <Caption tone="red" as="p">No se pudo cargar</Caption>
      <p>{{ cat.error }}</p>
      <button data-nav class="btn" @click="cat.reload">Reintentar</button>
    </div>
    <Home v-else-if="top.screen === 'home'" :cat="cat" :go="go" />
    <Shelf v-else-if="top.screen === 'shelf'" :key="depth" :params="top" :cat="cat" :go="go" />
    <Facets v-else-if="top.screen === 'facets'" :key="depth" :params="top" :cat="cat" :go="go" />
    <Today v-else-if="top.screen === 'today'" :cat="cat" :go="go" />
    <Assistant v-else-if="top.screen === 'assistant'" :cat="cat" :go="go" />
    <template v-else-if="top.screen === 'detail'">
      <Detail v-if="detailItem" :key="detailItem.id + depth" :item="detailItem" :go="go" />
      <div v-else class="boot"><p>Ese cómic ya no está.</p><button data-nav class="btn" @click="go.pop">Volver</button></div>
    </template>
    <Saver v-if="saver" :items="cat.items" @exit="exitSaver" />
  </div>
</template>
