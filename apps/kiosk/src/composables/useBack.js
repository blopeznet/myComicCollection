import { onBeforeUnmount, onMounted } from "vue";
import { pushBack } from "../input";

/** Registra "volver" mientras el componente está montado. */
export function useBack(fn) {
  let off;
  onMounted(() => { off = pushBack(() => fn()); });
  onBeforeUnmount(() => off?.());
}
