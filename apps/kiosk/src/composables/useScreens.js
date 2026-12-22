import { computed, onBeforeUnmount, onMounted, shallowRef } from "vue";

/** Pila de pantallas sincronizada con el historial (el botón/gesto "atrás" del dispositivo vuelve una pantalla). */
export function useScreens(initial) {
  const stack = shallowRef([initial]);
  const push = (s) => { history.pushState({ kiosk: true }, ""); stack.value = [...stack.value, s]; };
  const pop = () => { if (stack.value.length > 1) history.back(); };
  const home = () => { stack.value = [initial]; };
  const h = () => { if (stack.value.length > 1) stack.value = stack.value.slice(0, -1); };
  onMounted(() => window.addEventListener("popstate", h));
  onBeforeUnmount(() => window.removeEventListener("popstate", h));
  return { top: computed(() => stack.value[stack.value.length - 1]), depth: computed(() => stack.value.length), push, pop, home };
}
