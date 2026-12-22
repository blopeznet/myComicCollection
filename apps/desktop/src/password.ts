// Sin caracteres que se confunden al teclear (0/O, 1/l/I).
const SETS = ["ABCDEFGHJKLMNPQRSTUVWXYZ", "abcdefghijkmnpqrstuvwxyz", "23456789", "!@#$%*+-=?"];

/** Entero uniforme en [0, n) con el generador criptográfico (sin sesgo de módulo). */
function random(n: number): number {
  const limit = Math.floor(2 ** 32 / n) * n;
  const buf = new Uint32Array(1);
  do crypto.getRandomValues(buf);
  while (buf[0] >= limit);
  return buf[0] % n;
}

export function generatePassword(length = 12): string {
  const all = SETS.join("");
  // Uno de cada tipo y el resto al azar; después se mezcla.
  const chars = Array.from({ length }, (_, i) => {
    const set = SETS[i] ?? all;
    return set[random(set.length)];
  });
  for (let i = chars.length - 1; i > 0; i--) {
    const j = random(i + 1);
    [chars[i], chars[j]] = [chars[j], chars[i]];
  }
  return chars.join("");
}
