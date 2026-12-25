import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';

/** Pone «`title` · util_bbdd web» en la pestaña del navegador mientras la página está montada. */
export function usePageTitle(title: string): void {
  const { t } = useTranslation();
  const app = t('app.title');
  useEffect(() => {
    document.title = `${title} · ${app}`;
    // Al salir vuelve al genérico: si la página siguiente carga o falla, no hereda el nombre de la anterior.
    return () => {
      document.title = app;
    };
  }, [title, app]);
}
