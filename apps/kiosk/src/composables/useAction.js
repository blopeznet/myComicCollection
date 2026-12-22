import { onBeforeUnmount, onMounted } from "vue";

/** Escucha una acción del mando/teclado ("kiosk:action") mientras el componente está montado. */
export function useAction(name, fn) {
  const h = (e) => e.detail === name && fn();
  onMounted(() => window.addEventListener("kiosk:action", h));
  onBeforeUnmount(() => window.removeEventListener("kiosk:action", h));
}
