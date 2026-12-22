<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref } from "vue";
import { listen, type UnlistenFn } from "@tauri-apps/api/event";
import { api, type Report } from "./api";

const emit = defineEmits<{ imported: [] }>();
const log = ref<string[]>([]);
const busy = ref("");
const message = ref("");
const error = ref("");
const report = ref<Report | null>(null);
const logBox = ref<HTMLElement>();
let unlisten: UnlistenFn | undefined;

onMounted(async () => {
  unlisten = await listen<string>("sync-log", async ({ payload }) => {
    log.value = [...log.value.slice(-499), payload];
    await nextTick();
    logBox.value?.scrollTo(0, logBox.value.scrollHeight);
  });
});
onUnmounted(() => unlisten?.());

async function run(label: string, fn: () => Promise<unknown>) {
  busy.value = label;
  message.value = error.value = "";
  try {
    const out = await fn();
    if (typeof out === "string") message.value = out;
  } catch (e) {
    error.value = String(e);
  }
  busy.value = "";
}
const importData = (dryRun: boolean) =>
  run("Importando…", async () => {
    report.value = await api.import(dryRun);
    if (!dryRun) emit("imported");
    return dryRun ? "Simulación: no se ha guardado nada." : "Importado.";
  });
</script>

<template>
  <main class="panel">
    <h2>1. Descargar de Whakoom</h2>
    <p>Ejecuta el scraper. La primera vez tarda bastante.</p>
    <button :disabled="!!busy" @click="run('Descargando…', api.sync)">Sincronizar con Whakoom</button>
    <pre v-if="log.length" ref="logBox">{{ log.join("\n") }}</pre>

    <h2>2. Pasar a mi biblioteca</h2>
    <p>Tus cambios manuales se conservan.</p>
    <div class="row">
      <button :disabled="!!busy" @click="importData(true)">Simular</button>
      <button :disabled="!!busy" @click="importData(false)">Importar</button>
    </div>
    <div v-if="report">
      <p>
        {{ report.collections }} colecciones ({{ report.new_collections }} nuevas), {{ report.items }} números,
        {{ report.missing }} desaparecidos, {{ report.conflicts.length }} conflictos.
      </p>
      <ul>
        <li v-for="x in report.conflicts" :key="x">Conflicto (se mantiene tu cambio): {{ x }}</li>
        <li v-for="x in report.warnings.slice(0, 20)" :key="x">{{ x }}</li>
      </ul>
    </div>

    <h2>3. Copiar a la web</h2>
    <p>Copia cifrada para el kiosko. Después despliega la web desde el código.</p>
    <div class="row">
      <button :disabled="!!busy" @click="run('Cifrando…', api.copyToWeb)">Copiar a la web</button>
      <button :disabled="!!busy" @click="run('Exportando…', api.exportBundle)">Exportar en claro (solo local)</button>
    </div>
    <p v-if="busy" role="status">{{ busy }}</p>
    <p v-if="message" role="status">{{ message }}</p>
    <p v-if="error" class="error">{{ error }}</p>
  </main>
</template>
