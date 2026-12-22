import { afterEach, beforeEach, vi } from "vitest";

// matchMedia controlable: window.__dark = true simula prefers-color-scheme: dark.
const listeners = new Set();
beforeEach(() => {
  localStorage.clear();
  document.documentElement.removeAttribute("data-theme");
  document.body.className = "";
  history.replaceState(null, "", "/");
  window.__dark = false;
  listeners.clear();
  window.matchMedia = vi.fn((q) => ({
    get matches() { return /dark/.test(q) ? window.__dark : false; },
    media: q,
    addEventListener: (_, cb) => listeners.add(cb),
    removeEventListener: (_, cb) => listeners.delete(cb),
  }));
  window.__setDark = (v) => { window.__dark = v; listeners.forEach((cb) => cb({ matches: v })); };
  Element.prototype.scrollTo = () => {};
  HTMLElement.prototype.inert = false;
  URL.createObjectURL = vi.fn(() => "blob:x");
  URL.revokeObjectURL = vi.fn();
});
afterEach(() => { vi.unstubAllGlobals(); });
