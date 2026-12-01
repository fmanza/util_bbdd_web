/** Nombre máximo de una conexión (`String(100)` en el modelo). */
const MAX_NAME = 100;

/**
 * Nombre propuesto para la copia de `name`: «<name> (<label>)», y «(<label> 2)», «(<label> 3)»… si ya está entre
 * los `taken` (nombres de las conexiones propias, que son las que comparten la restricción única). Se recorta la base
 * para no pasar de 100 caracteres.
 */
export function copyName(name: string, taken: ReadonlySet<string>, label: string): string {
  for (let n = 1; ; n += 1) {
    const suffix = n === 1 ? ` (${label})` : ` (${label} ${n})`;
    const candidate = `${name.slice(0, MAX_NAME - suffix.length)}${suffix}`;
    if (!taken.has(candidate)) return candidate;
  }
}
