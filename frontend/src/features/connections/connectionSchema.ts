import type { TFunction } from 'i18next';
import { z } from 'zod';

import type { EngineDetail, EngineParam } from '../engines/useEngines';

/** Valores del formulario: los parámetros se editan como texto y Zod los convierte al tipo del catálogo. */
export interface ConnectionFormValues {
  name: string;
  description: string;
  password: string;
  read_only: boolean;
  visibility: 'private' | 'shared';
  params: Record<string, string>;
  /** Parámetro elegido de cada regla `one_of`, por su posición en `engine.rules`. */
  choices: Record<string, string>;
}

export interface ConnectionFormOutput {
  name: string;
  description: string;
  password: string | undefined;
  read_only: boolean;
  visibility: 'private' | 'shared';
  params: Record<string, unknown>;
}

/** Parámetros que se editan en el formulario (los secretos van en `password`; los bloqueados no se ofrecen). */
export function editableParams(engine: EngineDetail): EngineParam[] {
  return engine.params.filter((param) => param.kind !== 'secret' && param.kind !== 'blocked');
}

/** Visibles siempre: los obligatorios y los básicos de util_bbdd 8; el resto va en «Opciones avanzadas». */
export function isPrimary(param: EngineParam): boolean {
  return param.required || param.level === 'basic';
}

type EngineRule = EngineDetail['rules'][number];

/** Cualquier valor no vacío en una condición `when` (`ANY_VALUE` de util_bbdd). */
const ANY_VALUE = '*';

function parseBool(value: unknown): boolean | null {
  if (typeof value === 'boolean') return value;
  if (typeof value === 'number') return value !== 0;
  const text = String(value).trim().toLowerCase();
  if (['1', 'true', 'yes', 'y', 'on'].includes(text)) return true;
  if (['0', 'false', 'no', 'n', 'off', ''].includes(text)) return false;
  return null;
}

function hasValue(value: unknown): boolean {
  return value !== null && value !== undefined && !(typeof value === 'string' && value.trim() === '');
}

function same(value: unknown, expected: unknown): boolean {
  if (expected === ANY_VALUE) return hasValue(value);
  if (Array.isArray(expected)) return expected.some((item) => same(value, item));
  if (value === null || value === undefined) return false;
  if (typeof expected === 'boolean') return parseBool(value) === expected;
  return String(value).trim().toLowerCase() === String(expected).trim().toLowerCase();
}

/** Valor efectivo de un parámetro: el del formulario o, si está vacío, su valor por defecto. */
function effective(engine: EngineDetail, name: string, values: Record<string, unknown>): unknown {
  const value = values[name];
  if (hasValue(value)) return value;
  return engine.params.find((param) => param.name === name)?.default ?? null;
}

/** `true` si se cumple la condición `when` de una regla (igual, en lista o `*`), como `ParamRule` de util_bbdd. */
export function whenMatches(
  engine: EngineDetail,
  rule: EngineRule,
  values: Record<string, unknown>,
): boolean {
  return Object.entries(rule.when).every(([name, expected]) =>
    same(effective(engine, name, values), expected),
  );
}

/** Reglas `one_of` con su clave en `choices` (posición en `engine.rules`). */
export function oneOfRules(engine: EngineDetail): { key: string; rule: EngineRule }[] {
  return engine.rules.flatMap((rule, index) =>
    rule.kind === 'one_of' ? [{ key: String(index), rule }] : [],
  );
}

/** Elección inicial de un `one_of`: el que tiene valor; si ninguno, el primero de clase `plain` (no la dirección
 * completa, p. ej. el DSN de Oracle). */
export function defaultChoice(
  engine: EngineDetail,
  rule: EngineRule,
  stored: Record<string, unknown>,
): string {
  const withValue = rule.params.find((name) => hasValue(stored[name]));
  if (withValue) return withValue;
  const plain = rule.params.find((name) => engine.params.find((p) => p.name === name)?.kind === 'plain');
  return plain ?? rule.params[0] ?? '';
}

/** Parámetros que no se muestran ni se envían: los `one_of` no elegidos y los `applies_when` (sin `values`) cuya
 * condición no se cumple. */
export function hiddenParams(
  engine: EngineDetail,
  values: Record<string, unknown>,
  choices: Record<string, string>,
): Set<string> {
  const hidden = new Set<string>();
  for (const { key, rule } of oneOfRules(engine)) {
    for (const name of rule.params) if (name !== choices[key]) hidden.add(name);
  }
  for (const rule of engine.rules) {
    if (rule.kind === 'applies_when' && rule.values.length === 0 && !whenMatches(engine, rule, values)) {
      for (const name of rule.params) hidden.add(name);
    }
  }
  return hidden;
}

/** Valores de un parámetro que una regla `applies_when` con `values` no admite ahora (p. ej. `verify-ca` en Oracle
 * thick). */
export function blockedOptions(
  engine: EngineDetail,
  name: string,
  values: Record<string, unknown>,
): Set<string> {
  const blocked = new Set<string>();
  for (const rule of engine.rules) {
    if (
      rule.kind === 'applies_when' &&
      rule.values.length > 0 &&
      rule.params.includes(name) &&
      !whenMatches(engine, rule, values)
    ) {
      for (const value of rule.values) blocked.add(value.toLowerCase());
    }
  }
  return blocked;
}

/** Valor inicial (texto) de un parámetro: el guardado o vacío. Los valores por defecto se muestran como ayuda. */
export function toFormValue(param: EngineParam, value: unknown): string {
  if (value === undefined || value === null) return '';
  if (param.type === 'object') return JSON.stringify(value, null, 2);
  return String(value);
}

function paramSchema(param: EngineParam, t: TFunction) {
  const label = param.label || param.name;
  return z.string().transform((raw, ctx): unknown => {
    const value = raw.trim();
    if (value === '') {
      if (param.required) {
        ctx.addIssue({ code: 'custom', message: t('connections.form.required', { name: label }) });
        return z.NEVER;
      }
      return undefined;
    }
    switch (param.type) {
      case 'integer':
        if (!/^-?\d+$/.test(value)) {
          ctx.addIssue({ code: 'custom', message: t('connections.form.integer') });
          return z.NEVER;
        }
        return Number(value);
      case 'float':
        if (Number.isNaN(Number(value))) {
          ctx.addIssue({ code: 'custom', message: t('connections.form.number') });
          return z.NEVER;
        }
        return Number(value);
      case 'boolean':
        return value === 'true';
      case 'object':
        try {
          const parsed: unknown = JSON.parse(value);
          if (parsed === null || typeof parsed !== 'object' || Array.isArray(parsed))
            throw new Error('no es objeto');
          return parsed;
        } catch {
          ctx.addIssue({ code: 'custom', message: t('connections.form.json') });
          return z.NEVER;
        }
      default:
        if (param.options && !param.options.some((option) => option.value === value)) {
          ctx.addIssue({ code: 'custom', message: t('connections.form.option') });
          return z.NEVER;
        }
        return value;
    }
  });
}

/**
 * Esquema Zod generado desde el catálogo de util_bbdd 8 (`get_connection_spec`): tipos, opciones, rangos y reglas
 * (`one_of`, `requires`, `applies_when`). Adelanta los errores; util_bbdd vuelve a validar al guardar.
 *
 * @param hasStoredPassword En edición, si ya hay contraseña guardada (dejarla vacía la conserva).
 */
export function buildConnectionSchema(
  engine: EngineDetail,
  t: TFunction,
  { hasStoredPassword }: { hasStoredPassword: boolean },
): z.ZodType<ConnectionFormOutput, ConnectionFormValues> {
  const passwordRequired = engine.params.some((p) => p.kind === 'secret' && p.required) && !hasStoredPassword;
  const editable = editableParams(engine);
  const byName = new Map(editable.map((param) => [param.name, param]));
  const shape: Record<string, ReturnType<typeof paramSchema>> = {};
  for (const param of editable) {
    shape[param.name] = paramSchema(param, t);
  }
  const label = (name: string) => byName.get(name)?.label || name;
  return z
    .object({
      name: z
        .string()
        .trim()
        .min(1, t('connections.form.nameRequired'))
        .max(100, t('connections.form.tooLong', { max: 100 })),
      description: z
        .string()
        .trim()
        .max(500, t('connections.form.tooLong', { max: 500 })),
      password: z
        .string()
        .max(512, t('connections.form.tooLong', { max: 512 }))
        .refine((value) => !passwordRequired || value.length > 0, t('connections.form.passwordRequired'))
        .transform((value) => (value === '' ? undefined : value)),
      read_only: z.boolean(),
      visibility: z.enum(['private', 'shared']),
      params: z.object(shape),
      choices: z.record(z.string(), z.string()),
    })
    .superRefine((form, ctx) => {
      const hidden = hiddenParams(engine, form.params, form.choices);
      const issue = (name: string, message: string) =>
        ctx.addIssue({ code: 'custom', path: ['params', name], message });
      for (const rule of engine.rules) {
        if (rule.kind === 'requires' && whenMatches(engine, rule, form.params)) {
          for (const name of rule.params) {
            if (byName.has(name) && !hidden.has(name) && !hasValue(form.params[name])) {
              const when = Object.keys(rule.when).map(label).join(', ');
              issue(name, t('connections.form.requiredWhen', { name: label(name), when }));
            }
          }
        }
      }
      for (const { key } of oneOfRules(engine)) {
        const chosen = form.choices[key];
        if (chosen && byName.has(chosen) && !hasValue(form.params[chosen])) {
          issue(chosen, t('connections.form.required', { name: label(chosen) }));
        }
      }
      for (const [name, value] of Object.entries(form.params)) {
        if (hasValue(value) && blockedOptions(engine, name, form.params).has(String(value).toLowerCase())) {
          issue(name, t('connections.form.option'));
        }
      }
    })
    .transform((form) => {
      const hidden = hiddenParams(engine, form.params, form.choices);
      const params = Object.fromEntries(
        Object.entries(form.params).filter(([name, value]) => value !== undefined && !hidden.has(name)),
      );
      return {
        name: form.name,
        description: form.description,
        password: form.password,
        read_only: form.read_only,
        visibility: form.visibility,
        params,
      };
    });
}
