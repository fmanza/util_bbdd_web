// Contexto de la ayuda contextual (H1): abrir el panel lateral con un tema y que una pantalla fije el suyo (p. ej. el
// detalle de una ejecución, según su operación) en lugar del que sale de la ruta.

import { createContext, useContext, useEffect } from 'react';

import type { HelpTopic } from './helpMap';

export interface HelpContextValue {
  /** Abre el panel de ayuda con `topic` o, sin él, con el de la pantalla actual. */
  openHelp: (topic?: HelpTopic) => void;
  /** Tema fijado por la pantalla (o `null`: el de la ruta). */
  setScreenTopic: (topic: HelpTopic | null) => void;
}

export const HelpContext = createContext<HelpContextValue>({
  openHelp: () => undefined,
  setScreenTopic: () => undefined,
});

export function useHelp(): HelpContextValue {
  return useContext(HelpContext);
}

/** La pantalla fija su tema de ayuda mientras está montada. */
export function useScreenHelp(topic: HelpTopic | null): void {
  const { setScreenTopic } = useHelp();
  const page = topic?.page;
  const anchor = topic?.anchor;
  useEffect(() => {
    setScreenTopic(page ? { page, anchor } : null);
    return () => setScreenTopic(null);
  }, [setScreenTopic, page, anchor]);
}
