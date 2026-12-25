import createClient, { type Middleware } from 'openapi-fetch';

import i18n, { currentLanguage } from '../i18n';
import type { paths } from './schema';

/** Con TLS la cookie lleva el prefijo `__Host-` (ASVS 3.4.4); en desarrollo (HTTP) no. */
export const CSRF_COOKIES = ['__Host-ubw_csrf', 'ubw_csrf'] as const;
export const CSRF_HEADER = 'X-CSRF-Token';
const UNSAFE_METHODS = new Set(['POST', 'PUT', 'PATCH', 'DELETE']);

// Idioma de la interfaz en cada petición (el backend aún responde en español; base para traducir sus mensajes).
const languageMiddleware: Middleware = {
  onRequest({ request }) {
    request.headers.set('Accept-Language', currentLanguage());
    return request;
  },
};

/** Valor de una cookie legible por JavaScript (solo `ubw_csrf`; la de sesión es `HttpOnly`). */
export function readCookie(name: string): string | undefined {
  const prefix = `${name}=`;
  const entry = document.cookie.split('; ').find((part) => part.startsWith(prefix));
  return entry === undefined ? undefined : decodeURIComponent(entry.slice(prefix.length));
}

// Doble envío CSRF (ADR-003): copia la cookie `ubw_csrf` en la cabecera de todo método no seguro, salvo que la
// llamada ya la traiga (el login la toma de `GET /auth/csrf`).
const csrfMiddleware: Middleware = {
  onRequest({ request }) {
    if (UNSAFE_METHODS.has(request.method) && !request.headers.has(CSRF_HEADER)) {
      const token = CSRF_COOKIES.map(readCookie).find(Boolean);
      if (token) {
        request.headers.set(CSRF_HEADER, token);
      }
    }
    return request;
  },
};

// Cliente tipado generado desde openapi/openapi.json (npm run gen:api). Mismo origen: la cookie de sesión viaja
// sola y no hace falta CORS.
// `fetch` se resuelve en cada llamada (no al crear el cliente) para que los tests puedan sustituirlo.
export const api = createClient<paths>({
  baseUrl: globalThis.location.origin,
  credentials: 'same-origin',
  fetch: (request) => globalThis.fetch(request),
});
api.use(csrfMiddleware, languageMiddleware);

export interface ProblemFieldError {
  loc: (string | number)[];
  msg: string;
  type?: string;
  /** Código estable del error del campo (clave del mensaje o `type` de Pydantic, ADR-015). */
  code?: string;
}

export interface Problem {
  title: string;
  status: number;
  detail?: string;
  /**
   * Código estable, independiente del idioma (ADR-015): `runs.preview_expired`, `connection_not_found`… Solo lo traen
   * las respuestas de la API; un proxy o una caída no.
   */
  code?: string;
  /** Errores por campo (422): `loc` como en FastAPI, p. ej. `["body", "params", "host"]`. */
  errors?: ProblemFieldError[];
  /** Identificador de la petición (cabecera `X-Request-ID`): la «referencia» que se da a soporte. */
  request_id?: string;
}

export class ApiError extends Error {
  readonly problem: Problem;

  constructor(problem: Problem) {
    super(problem.detail ?? problem.title);
    this.name = 'ApiError';
    this.problem = problem;
  }

  get status(): number {
    return this.problem.status;
  }
}

function isProblem(error: unknown): error is Problem {
  return typeof error === 'object' && error !== null && 'title' in error && 'status' in error;
}

/** Devuelve `data` o lanza `ApiError` con el *problem details* de la API (RFC 9457). */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.data !== undefined) {
    return result.data;
  }
  // Un proxy (413, 502…) responde HTML o nada: `error` es entonces un texto, no un *problem details*.
  const problem: Problem = isProblem(result.error)
    ? result.error
    : { title: result.response.statusText || i18n.t('common.error'), status: result.response.status };
  const requestId = problem.request_id ?? result.response.headers.get('X-Request-ID') ?? undefined;
  throw new ApiError(requestId ? { ...problem, request_id: requestId } : problem);
}

/** Como `unwrap`, para respuestas sin cuerpo (`204`). */
export function ensureOk(result: { error?: unknown; response: Response }): void {
  if (!result.response.ok) {
    unwrap(result);
  }
}

export function isApiError(error: unknown, status?: number): error is ApiError {
  return error instanceof ApiError && (status === undefined || error.status === status);
}
