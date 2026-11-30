import { describe, expect, it } from 'vitest';

import { csvCell, csvSeparator, toCsv } from './csv';

describe('informes CSV (ADR-016, regla 9)', () => {
  it('neutraliza las celdas que una hoja de cálculo tomaría por fórmulas (CSV injection)', () => {
    for (const formula of ['=1+1', '+SUM(A1)', '-2+3', '@cmd', '\tx', '\rx']) {
      expect(csvCell(formula, ';').startsWith("'") || csvCell(formula, ';').startsWith('"\'')).toBe(true);
    }
    expect(csvCell('=HYPERLINK("http://x")', ';')).toBe('"\'=HYPERLINK(""http://x"")"');
    // Los números (también negativos) se quedan como números.
    expect(csvCell(-5, ';')).toBe('-5');
    expect(csvCell('tabla', ';')).toBe('tabla');
    expect(csvCell(null, ';')).toBe('');
  });

  it('entrecomilla el separador, las comillas y los saltos de línea', () => {
    expect(csvCell('a;b', ';')).toBe('"a;b"');
    expect(csvCell('a,b', ';')).toBe('a,b');
    expect(csvCell('a,b', ',')).toBe('"a,b"');
    expect(csvCell('dice "hola"', ';')).toBe('"dice ""hola"""');
    expect(csvCell('dos\nlíneas', ';')).toBe('"dos\nlíneas"');
  });

  it('separador según el idioma, BOM y fin de línea CRLF', () => {
    expect(csvSeparator('es')).toBe(';');
    expect(csvSeparator('en-GB')).toBe(',');
    const csv = toCsv(['Tabla', 'Filas'], [['t001', 5]], ';');
    expect(csv.codePointAt(0)).toBe(0xfeff);
    expect(csv.slice(1)).toBe('Tabla;Filas\r\nt001;5\r\n');
  });
});
