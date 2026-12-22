<script setup lang="ts">
import { onMounted, reactive, ref } from "vue";
import { api, cover, type Collection, type Item, type Patch } from "./api";

const props = defineProps<{ uid: string }>();
const emit = defineEmits<{ changed: [] }>();

const c = ref<Collection | null>(null);
const error = ref("");
const form = reactive({
  title: "", publisher: "", format: "", format_detail: "", edition_status: "", total_issues: "" as string | number,
  owned_count: "" as string | number, authors: "", tags: "", synopsis: "", notes: "",
});
const newItem = reactive({ number: "", title: "" });

const lines = (s: string) => s.split("\n").map((x) => x.trim()).filter(Boolean);
const num = (v: string | number) => (v === "" ? null : Number(v));

async function load() {
  const data = await api.get(props.uid);
  c.value = data;
  Object.assign(form, {
    title: data.title, publisher: data.publisher ?? "", format: data.format ?? "",
    format_detail: data.format_detail ?? "", edition_status: data.edition_status ?? "",
    total_issues: data.total_issues ?? "", owned_count: data.owned_count ?? "",
    authors: data.authors.join("\n"), tags: data.tags.join("\n"),
    synopsis: data.synopsis ?? "", notes: data.notes ?? "",
  });
}
async function act(fn: () => Promise<unknown>) {
  try {
    await fn();
    error.value = "";
    await load();
    emit("changed");
  } catch (e) {
    error.value = String(e);
  }
}
/** Solo envía lo que ha cambiado, para no crear ediciones manuales sin querer. */
function save() {
  const d = c.value!;
  const next: Patch = {
    title: form.title, publisher: form.publisher || null, format: form.format || null,
    format_detail: form.format_detail || null, edition_status: form.edition_status || null,
    total_issues: num(form.total_issues), owned_count: num(form.owned_count),
    authors: lines(form.authors), tags: lines(form.tags),
    synopsis: form.synopsis || null, notes: form.notes || null,
  };
  const patch = Object.fromEntries(
    Object.entries(next).filter(([k, v]) => JSON.stringify(v) !== JSON.stringify(d[k as keyof Collection])),
  );
  return act(() => api.save(props.uid, patch));
}
function saveItem(item: Item, field: "number" | "title", event: Event) {
  const value = (event.target as HTMLInputElement).value || null;
  if (value !== item[field]) act(() => api.save(item.uid, { [field]: value }));
}
function move(index: number, step: number) {
  const uids = c.value!.items.map((i) => i.uid);
  const to = index + step;
  if (to < 0 || to >= uids.length) return;
  [uids[index], uids[to]] = [uids[to], uids[index]];
  act(() => api.save(props.uid, { item_order: uids }));
}
function upload(uid: string, event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (file) act(() => api.setCover(uid, file));
  input.value = "";
}
function addItem() {
  act(async () => {
    await api.createItem(props.uid, newItem.number, newItem.title);
    newItem.number = newItem.title = "";
  });
}
onMounted(() => act(async () => {}));
</script>

<template>
  <section v-if="c" class="editor">
    <p v-if="error" class="error">{{ error }}</p>
    <div class="top">
      <label class="cover">
        <img :src="cover(c.cover_medium)" alt="Portada" />
        <span>Cambiar portada</span>
        <input type="file" accept="image/jpeg,image/png,image/webp" @change="upload(uid, $event)" />
      </label>
      <form @submit.prevent="save">
        <label>Título<input v-model="form.title" required /></label>
        <label>Editorial<input v-model="form.publisher" /></label>
        <label>Formato<input v-model="form.format" /></label>
        <label>Detalle de formato<input v-model="form.format_detail" /></label>
        <label>Estado de la edición<input v-model="form.edition_status" /></label>
        <label>Números que tengo<input v-model="form.owned_count" type="number" min="0" /></label>
        <label>Números totales<input v-model="form.total_issues" type="number" min="0" /></label>
        <label>Autores (uno por línea)<textarea v-model="form.authors" rows="4" /></label>
        <label>Etiquetas (una por línea)<textarea v-model="form.tags" rows="2" /></label>
        <label>Sinopsis<textarea v-model="form.synopsis" rows="6" /></label>
        <label>Notas privadas (no se publican)<textarea v-model="form.notes" rows="2" /></label>
        <div class="row">
          <button type="submit">Guardar</button>
          <button type="button" @click="act(() => api.save(uid, { hidden: !c!.hidden }))">
            {{ c.hidden ? "Mostrar" : "Ocultar" }}
          </button>
          <button type="button" @click="act(() => api.save(uid, { deleted: !c!.deleted }))">
            {{ c.deleted ? "Recuperar" : "Borrar" }}
          </button>
          <button v-if="c.overridden.length" type="button" @click="act(() => api.reset(uid, c!.overridden))">
            Volver a los datos originales ({{ c.overridden.length }} cambios)
          </button>
        </div>
      </form>
    </div>

    <h2>Números ({{ c.items.length }})</h2>
    <ol>
      <li v-for="(item, i) in c.items" :key="item.uid" :class="{ faded: item.hidden || item.deleted }">
        <label class="cover small">
          <img :src="cover(item.cover)" alt="Cambiar portada" loading="lazy" />
          <input type="file" accept="image/jpeg,image/png,image/webp" @change="upload(item.uid, $event)" />
        </label>
        <input :value="item.number" aria-label="Número" class="number" @change="saveItem(item, 'number', $event)" />
        <input :value="item.title" aria-label="Título del número" @change="saveItem(item, 'title', $event)" />
        <small v-if="item.missing_since">ya no está en Whakoom</small>
        <button :disabled="i === 0" aria-label="Subir" @click="move(i, -1)">↑</button>
        <button :disabled="i === c.items.length - 1" aria-label="Bajar" @click="move(i, 1)">↓</button>
        <button @click="act(() => api.save(item.uid, { hidden: !item.hidden }))">
          {{ item.hidden ? "Mostrar" : "Ocultar" }}
        </button>
      </li>
    </ol>
    <form class="row" @submit.prevent="addItem">
      <input v-model="newItem.number" placeholder="Número" class="number" />
      <input v-model="newItem.title" placeholder="Título" />
      <button>Añadir número</button>
    </form>
  </section>
  <p v-else class="empty">{{ error || "Cargando…" }}</p>
</template>
