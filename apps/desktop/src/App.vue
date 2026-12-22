<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { api, cover, type Summary } from "./api";
import CollectionEditor from "./CollectionEditor.vue";
import SyncView from "./SyncView.vue";
import UsersView from "./UsersView.vue";

const tabs = ["Biblioteca", "Sincronizar", "Usuarios"] as const;
const tab = ref<(typeof tabs)[number]>("Biblioteca");
const list = ref<Summary[]>([]);
const query = ref("");
const selected = ref<string | null>(null);
const newTitle = ref("");
const error = ref("");

const plain = (s: string) => s.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
const shown = computed(() => {
  const q = plain(query.value.trim());
  return list.value.filter((c) => !q || plain(`${c.title} ${c.publisher ?? ""} ${c.format ?? ""}`).includes(q));
});

async function reload() {
  try {
    list.value = await api.list();
    error.value = "";
  } catch (e) {
    error.value = String(e);
  }
}
async function create() {
  if (!newTitle.value.trim()) return;
  selected.value = await api.createCollection(newTitle.value);
  newTitle.value = "";
  await reload();
}
onMounted(reload);
</script>

<template>
  <header>
    <button v-for="t in tabs" :key="t" :class="{ active: tab === t }" @click="tab = t">{{ t }}</button>
  </header>
  <p v-if="error" class="error">{{ error }}</p>

  <main v-if="tab === 'Biblioteca'" class="library">
    <aside>
      <input v-model="query" type="search" :placeholder="`Buscar en ${list.length} colecciones`" />
      <ul>
        <li v-for="c in shown" :key="c.uid">
          <button :class="{ active: selected === c.uid, faded: c.hidden || c.deleted }" @click="selected = c.uid">
            <img :src="cover(c.cover_thumb)" alt="" loading="lazy" />
            <span>
              <strong>{{ c.title }}</strong>
              <small>{{ c.publisher }} · {{ c.owned_count ?? "?" }}/{{ c.total_issues ?? "?" }}</small>
              <small v-if="c.deleted">borrada</small>
              <small v-else-if="c.hidden">oculta</small>
              <small v-if="c.missing_since">ya no está en Whakoom</small>
            </span>
          </button>
        </li>
      </ul>
      <form class="row" @submit.prevent="create">
        <input v-model="newTitle" placeholder="Nueva colección" />
        <button>Crear</button>
      </form>
    </aside>
    <CollectionEditor v-if="selected" :key="selected" :uid="selected" @changed="reload" />
    <p v-else class="empty">{{ list.length ? "Elige una colección." : "Biblioteca vacía: ve a Sincronizar." }}</p>
  </main>
  <SyncView v-else-if="tab === 'Sincronizar'" @imported="reload" />
  <UsersView v-else />
</template>
