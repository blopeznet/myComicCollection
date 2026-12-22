import { computed, reactive, shallowRef, ref, watch } from "vue";
import { adapt } from "@mycollection/shared/collection";
import { buildIndex } from "@mycollection/shared/search";

/** Catálogo de la biblioteca abierta. Devuelve un objeto reactive: los refs se desenvuelven al leerlos. */
export function useCatalog(library) {
  const items = shallowRef([]);
  const loading = ref(true);
  const error = ref("");
  async function reload() {
    if (!library.value) return;
    loading.value = true; error.value = "";
    try {
      items.value = (await library.value.collections()).map(adapt);
    } catch (e) { error.value = e.message; }
    finally { loading.value = false; }
  }
  watch(library, reload);
  const index = computed(() => buildIndex(items.value));
  const byId = computed(() => new Map(items.value.map((i) => [i.id, i])));
  return reactive({ items, index, byId, loading, error, reload });
}
