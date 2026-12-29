import { ActionIcon, CopyButton, Tooltip, VisuallyHidden } from '@mantine/core';

/** Botón de icono «Copiar»; el resultado se anuncia en una región siempre montada (WCAG 4.1.3). */
export function CopyIcon({
  value,
  label,
  copiedLabel,
}: {
  value: string;
  label: string;
  copiedLabel: string;
}) {
  return (
    <CopyButton value={value}>
      {({ copied, copy }) => (
        <>
          <Tooltip label={copied ? copiedLabel : label} withArrow>
            <ActionIcon variant="subtle" onClick={copy} aria-label={label}>
              {copied ? '✓' : '⧉'}
            </ActionIcon>
          </Tooltip>
          <VisuallyHidden role="status">{copied ? copiedLabel : ''}</VisuallyHidden>
        </>
      )}
    </CopyButton>
  );
}
