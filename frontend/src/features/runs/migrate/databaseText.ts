import type { DatabaseOptions } from './useMigrate';

/** Motores en los que se elige la base; en Oracle el destino es el usuario de la conexión. */
export const DATABASE_ENGINES: readonly string[] = ['mariadb', 'mysql', 'postgresql', 'sqlserver'];

/** Charset y collation que el plan fija para las tablas; `null` = los de la base. */
export interface PlanText {
  charset: string | null;
  collation: string | null;
}

/** Charset propuesto si el plan no fija ninguno. */
const PROPOSED_CHARSET: Readonly<Record<string, string>> = {
  mariadb: 'utf8mb4',
  mysql: 'utf8mb4',
  postgresql: 'UTF8',
};
export const sameText = (a: string, b: string) => a.toLowerCase() === b.toLowerCase();

/** Collations del charset elegido; las que no son de ninguno valen para todos. */
export function collationsOf(options: DatabaseOptions, charset: string) {
  return options.collations.filter((c) => !charset || !c.charset || sameText(c.charset, charset));
}

/** Valores de partida: los del plan, si el servidor los tiene; si no, los habituales del motor. */
export function proposedText(options: DatabaseOptions, engine: string, plan: PlanText) {
  const collationRow = options.collations.find((c) => plan.collation && sameText(c.name, plan.collation));
  const wanted = plan.charset ?? collationRow?.charset ?? PROPOSED_CHARSET[engine] ?? '';
  const charset = options.charsets.find((c) => sameText(c, wanted)) ?? options.default_charset ?? '';
  return { charset, collation: collationRow?.name ?? defaultCollation(options, charset) };
}

/** La collation que pondría el servidor para ese charset; '' = que la ponga él. */
export function defaultCollation(options: DatabaseOptions, charset: string): string {
  const candidates = collationsOf(options, charset);
  const server = candidates.find((c) => c.name === options.default_collation);
  return (server ?? candidates.find((c) => c.default))?.name ?? '';
}
