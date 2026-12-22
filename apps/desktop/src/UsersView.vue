<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api } from "./api";
import { generatePassword } from "./password";

const users = ref<string[]>([]);
const email = ref("");
const password = ref("");
const visible = ref(false);
const copied = ref(false);
const confirming = ref("");
const busy = ref(false);
const error = ref("");

async function act(fn: () => Promise<unknown>) {
  busy.value = true;
  try {
    await fn();
    error.value = "";
    users.value = await api.users();
  } catch (e) {
    error.value = String(e);
  }
  busy.value = false;
}
function generate() {
  password.value = generatePassword();
  visible.value = true;
  copied.value = false;
}
async function copy() {
  try {
    await navigator.clipboard.writeText(password.value);
    copied.value = true;
  } catch {
    error.value = "No se pudo copiar: selecciona la contraseña y cópiala a mano.";
  }
}
const add = () =>
  act(async () => {
    await api.addUser(email.value, password.value);
    email.value = password.value = "";
  });
const remove = (u: string) => {
  if (confirming.value !== u) return void (confirming.value = u);
  confirming.value = "";
  act(() => api.removeUser(u));
};
onMounted(() => act(async () => {}));
</script>

<template>
  <main class="panel">
    <h2>Usuarios de la web</h2>
    <p>Los cambios se aplican al volver a copiar a la web y desplegar.</p>
    <ul>
      <li v-for="u in users" :key="u" class="row">
        <span>{{ u }}</span>
        <button :disabled="busy" @click="remove(u)">{{ confirming === u ? "Confirmar baja" : "Quitar" }}</button>
      </li>
      <li v-if="!users.length">Ninguno todavía.</li>
    </ul>
    <form @submit.prevent="add">
      <label>Email<input v-model="email" type="email" required /></label>
      <label>
        Contraseña (10 o más, con mayúscula, minúscula, número y carácter especial)
        <input v-model="password" :type="visible ? 'text' : 'password'" minlength="10" required @input="copied = false" />
      </label>
      <div class="row">
        <button type="button" @click="generate">Generar</button>
        <button type="button" :disabled="!password" @click="copy">{{ copied ? "Copiada" : "Copiar" }}</button>
        <button type="button" @click="visible = !visible">{{ visible ? "Ocultar" : "Ver" }}</button>
      </div>
      <p>Cópiala antes de guardar: después no se puede consultar.</p>
      <button :disabled="busy">Guardar usuario</button>
    </form>
    <p>Repetir un email cambia su contraseña.</p>
    <p v-if="error" class="error">{{ error }}</p>
  </main>
</template>
