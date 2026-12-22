// Entrada unificada del visor: teclado, mando (Gamepad API) y táctil → acciones + foco espacial.
// Acciones: up/down/left/right (mover foco), select, back, y eventos "kiosk:action" para
// search / random / home / pageprev / pagenext (los escucha quien corresponda).

const FOCUSABLE = "[data-nav]:not([disabled])";
const backStack = [];

/** Registra un manejador de "volver" (el último registrado manda). Devuelve la función de baja. */
export function pushBack(fn) {
  backStack.push(fn);
  return () => { const i = backStack.lastIndexOf(fn); if (i >= 0) backStack.splice(i, 1); };
}

const isTyping = (el) => !!el && (el.tagName === "TEXTAREA" || (el.tagName === "INPUT" && !["button", "checkbox", "radio"].includes(el.type)));
const visible = (el) => { const r = el.getBoundingClientRect(); return (r.width > 0 && r.height > 0) || el.hasAttribute("data-nav-force"); };
const roots = () => document.querySelectorAll("[data-nav-root]");
const activeRoot = () => { const r = roots(); return r[r.length - 1] || document.body; };

export function moveFocus(dir, root = activeRoot()) {
  const els = [...root.querySelectorAll(FOCUSABLE)].filter(visible);
  if (!els.length) return false;
  const cur = document.activeElement;
  if (!cur || !els.includes(cur)) { els[0].focus(); return true; }
  const c = cur.getBoundingClientRect();
  const cx = c.left + c.width / 2, cy = c.top + c.height / 2;
  let best = null, bestScore = Infinity;
  for (const el of els) {
    if (el === cur) continue;
    const r = el.getBoundingClientRect();
    const dx = r.left + r.width / 2 - cx, dy = r.top + r.height / 2 - cy;
    const [main, cross] = dir === "left" ? [-dx, Math.abs(dy)] : dir === "right" ? [dx, Math.abs(dy)] : dir === "up" ? [-dy, Math.abs(dx)] : [dy, Math.abs(dx)];
    if (main <= 1) continue;
    const score = main + cross * 2.5;
    if (score < bestScore) { bestScore = score; best = el; }
  }
  if (!best) return false;
  best.focus({ preventScroll: true });
  best.scrollIntoView?.({ block: "nearest", inline: "nearest", behavior: "smooth" });
  return true;
}

export function handle(name, e) {
  window.dispatchEvent(new Event("kiosk:activity"));
  if (["up", "down", "left", "right"].includes(name)) {
    if (e && isTyping(e.target) && (name === "left" || name === "right")) return; // cursor del texto
    if (moveFocus(name)) e?.preventDefault();
  } else if (name === "select") {
    document.activeElement?.click?.();
  } else if (name === "back") {
    backStack[backStack.length - 1]?.();
  } else {
    window.dispatchEvent(new CustomEvent("kiosk:action", { detail: name }));
  }
}

const KEYS = { ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right", PageUp: "pageprev", PageDown: "pagenext", Escape: "back" };
const KEYS_IDLE = { Backspace: "back", "/": "search", r: "random", h: "home" }; // solo fuera de campos de texto

export function onKeyDown(e) {
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  let name = KEYS[e.key];
  if (name === "back" && isTyping(e.target)) { e.target.blur(); window.dispatchEvent(new Event("kiosk:activity")); return; }
  if (!name && !isTyping(e.target)) name = KEYS_IDLE[e.key];
  if (name === "search" || name === "random" || name === "home" || name === "back") e.preventDefault();
  if (name) handle(name, e);
  else window.dispatchEvent(new Event("kiosk:activity"));
}

/** Mando estándar: cruceta/stick = mover, A = elegir, B = volver, X = sorpresa, Y = buscar, LB/RB = saltar página, Start = inicio. */
export function startGamepad() {
  if (typeof navigator === "undefined" || !navigator.getGamepads) return () => {};
  const prev = {};
  const next = {};
  let raf = 0;
  const MAP = { up: [12], down: [13], left: [14], right: [15], select: [0], back: [1], random: [2], search: [3], pageprev: [4], pagenext: [5], home: [9] };
  const tick = (t) => {
    const down = {};
    for (const gp of navigator.getGamepads() || []) {
      if (!gp) continue;
      const ax = gp.axes[0] || 0, ay = gp.axes[1] || 0;
      for (const [k, btns] of Object.entries(MAP)) down[k] = down[k] || btns.some((b) => gp.buttons[b]?.pressed);
      down.left = down.left || ax < -0.6; down.right = down.right || ax > 0.6;
      down.up = down.up || ay < -0.6; down.down = down.down || ay > 0.6;
    }
    for (const k of Object.keys(MAP)) {
      if (down[k] && !prev[k]) { next[k] = t + 380; handle(k); }
      else if (down[k] && ["up", "down", "left", "right"].includes(k) && t >= next[k]) { next[k] = t + 110; handle(k); } // repetición al mantener
      prev[k] = !!down[k];
    }
    raf = requestAnimationFrame(tick);
  };
  raf = requestAnimationFrame(tick);
  return () => cancelAnimationFrame(raf);
}
