import { onBeforeUnmount, onMounted } from "vue";

/** Pantalla encendida (Wake Lock), donde el navegador lo permita. */
export function useWakeLock() {
  let lock = null;
  const grab = async () => { try { lock = await navigator.wakeLock?.request("screen"); } catch { /* no soportado / sin gesto */ } };
  const vis = () => document.visibilityState === "visible" && grab();
  onMounted(() => {
    grab();
    document.addEventListener("visibilitychange", vis);
    window.addEventListener("pointerdown", grab, { once: true });
  });
  onBeforeUnmount(() => { document.removeEventListener("visibilitychange", vis); lock?.release?.().catch(() => {}); });
}

export const toggleFullscreen = () => {
  if (document.fullscreenElement) document.exitFullscreen?.();
  else document.documentElement.requestFullscreen?.().catch(() => {});
};
