<script setup>
import { nextTick, onMounted, ref } from "vue";
import Caption from "./Caption.vue";
import { fetchVault, openLibrary } from "../library";

const emit = defineEmits(["open"]);
const email = ref("");
const password = ref("");
const error = ref("");
const busy = ref(true);
const vault = ref(null);
const emailBox = ref(null);

onMounted(async () => {
  try {
    if (!globalThis.crypto?.subtle) throw new Error("Abre la web por https:// o desde localhost: sin eso el navegador no puede descifrar.");
    vault.value = await fetchVault();
    if (!vault.value) throw new Error("Esta web no tiene biblioteca: usa «Copiar a la web» en el gestor y vuelve a desplegar.");
  } catch (e) { error.value = e.message; }
  busy.value = false;
  await nextTick();
  emailBox.value?.focus();
});

async function submit() {
  busy.value = true; error.value = "";
  try {
    emit("open", await openLibrary(vault.value, email.value, password.value));
  } catch (e) { error.value = e.message; busy.value = false; }
}
</script>

<template>
  <main class="kiosk title" data-nav-root>
    <div class="title__burst" aria-hidden="true" />
    <h1 class="title__logo"><span>MI</span> COMICTECA</h1>
    <form v-if="vault" class="login" @submit.prevent="submit">
      <label>Email<input ref="emailBox" v-model="email" data-nav type="email" name="email" autocomplete="username" required /></label>
      <label>Contraseña<input v-model="password" data-nav type="password" name="password" autocomplete="current-password" required /></label>
      <button data-nav class="btn" :disabled="busy">{{ busy ? "Abriendo…" : "Entrar" }}</button>
    </form>
    <Caption v-if="error" tone="red" as="p" role="alert">{{ error }}</Caption>
  </main>
</template>
