import { ScrollArea } from '@mantine/core';

import { HighlightedCode } from '../results/CodeView';

/** SQL con resaltado, sin scroll propio (el explorador usa un área a toda altura). Variante SQL de `HighlightedCode`. */
export function SqlCode({ code }: { code: string }) {
  return <HighlightedCode code={code} language="sql" />;
}

/** SQL con resaltado en un área con alto máximo (vista previa de la migración y de la carga). */
export function SqlBlock({
  code,
  maxHeight = 360,
  label,
}: {
  code: string;
  maxHeight?: number;
  label?: string;
}) {
  return (
    <ScrollArea.Autosize mah={maxHeight} aria-label={label}>
      <SqlCode code={code} />
    </ScrollArea.Autosize>
  );
}
