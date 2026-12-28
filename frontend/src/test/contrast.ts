/** Canales de un color `#rrggbb`, `rgb()` o `rgba()` opaco. */
function channels(color: string): number[] {
  if (color.startsWith('#')) {
    const hex = color.length === 4 ? color.replace(/[^#]/g, '$&$&') : color;
    return [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  }
  return (color.match(/[\d.]+/g) ?? []).slice(0, 3).map(Number);
}

/** Luminancia relativa (WCAG 2.2). */
function luminance(color: string): number {
  const [r, g, b] = channels(color).map((channel) => {
    const v = channel / 255;
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  }) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** Ratio de contraste (WCAG 2.2) entre dos colores opacos. */
export function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (hi + 0.05) / (lo + 0.05);
}
