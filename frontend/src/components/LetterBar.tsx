import { Button, Group } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import { OTHER_LETTER } from './letters';

/** Botones de letra de una lista de nombres. Con `all`, el primero quita el filtro (`active === null`). */
export function LetterBar({
  letters,
  active,
  onSelect,
  all = false,
}: {
  letters: readonly string[];
  active: string | null;
  onSelect: (letter: string | null) => void;
  all?: boolean;
}) {
  const { t } = useTranslation();
  return (
    <Group gap={4} role="group" aria-label={t('lists.letters')}>
      {[...(all ? [null] : []), ...letters].map((letter) => (
        <Button
          key={letter ?? ''}
          size="compact-xs"
          variant={letter === active ? 'filled' : 'default'}
          aria-pressed={letter === active}
          onClick={() => onSelect(letter)}
        >
          {letter === null
            ? t('lists.allLetters')
            : letter === OTHER_LETTER
              ? t('lists.otherLetters')
              : letter.toUpperCase()}
        </Button>
      ))}
    </Group>
  );
}
