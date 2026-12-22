import { onBeforeUnmount, ref, watch } from "vue";

export function useDebounced(source, ms) {
  const v = ref(source.value);
  let t;
  watch(source, (val) => { clearTimeout(t); t = setTimeout(() => { v.value = val; }, val ? ms : 0); });
  onBeforeUnmount(() => clearTimeout(t));
  return v;
}
