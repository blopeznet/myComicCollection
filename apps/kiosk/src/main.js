import { createApp } from "vue";
import "@fontsource/bangers/latin-400.css";
import "@fontsource/bangers/latin-ext-400.css";
import App from "./App.vue";
import "./assets/kiosk.css";

createApp(App).mount("#kiosk");

if (import.meta.env.PROD && "serviceWorker" in navigator) {
  navigator.serviceWorker.register(`${import.meta.env.BASE_URL}sw.js`).catch(() => {}); // sin caché sigue funcionando
}
