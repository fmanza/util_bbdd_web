// Informes CSV generados en el navegador (ADR-016, regla 9): UTF-8 con BOM (Excel lo abre con tildes), separador según
// el idioma (`;` en español, como espera Excel con la configuración regional española; `,` en inglés) y celdas que
// empiezan por `=`, `+`, `-`, `@`, tabulador o retorno neutralizadas con `'` (CSV injection, OWASP).

export type CsvCell = string | number | boolean | null | undefined;

/** Marca de orden de bytes: Excel abre el CSV como UTF-8. */
const BOM = String.fromCodePoint(0xfeff);
/** Caracteres con los que una hoja de cálculo interpreta la celda como fórmula. */
const FORMULA_START = /^[=+\-@\t\r]/;

/** Celda escapada: neutraliza fórmulas y entrecomilla si contiene el separador, comillas o saltos de línea. */
export function csvCell(value: CsvCell, separator: string): string {
  if (value === null || value === undefined) return '';
  // Los números negativos no son fórmulas: se dejan tal cual para que la hoja los lea como números.
  let text = String(value);
  if (typeof value !== 'number' && FORMULA_START.test(text)) text = `'${text}`;
  return text.includes(separator) || /["\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}

/** Separador del CSV según el idioma de la interfaz. */
export function csvSeparator(language: string): string {
  return language.startsWith('es') ? ';' : ',';
}

/** Contenido CSV (con BOM y fin de línea CRLF, el de RFC 4180). */
export function toCsv(headers: string[], rows: CsvCell[][], separator: string): string {
  const lines = [headers, ...rows].map((row) => row.map((cell) => csvCell(cell, separator)).join(separator));
  return `${BOM}${lines.join('\r\n')}\r\n`;
}

/** Descarga `content` como fichero (sin pasar por el servidor). */
export function downloadText(filename: string, content: string, type = 'text/csv;charset=utf-8'): void {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.rel = 'noopener';
  document.body.append(link);
  link.click();
  link.remove();
  // Se libera después: algún navegador empieza la descarga de forma asíncrona tras el clic.
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
