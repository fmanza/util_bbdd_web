import type { ConnectionInfo } from '../features/connections/useConnections';
import type { EngineDetail } from '../features/engines/useEngines';

const capabilities = {
  async_supported: true,
  migrate_source: true,
  migrate_target: true,
  readiness: true,
  documentation: true,
  graphs: true,
  compare: true,
  dump: true,
  dump_constraints: true,
  bulk: true,
};

type EngineParam = EngineDetail['params'][number];

/** Parámetro de conexión con los campos de util_bbdd 8 (grupo, nivel, etiqueta, ayuda…) por defecto. */
function param(fields: Partial<EngineParam> & Pick<EngineParam, 'name' | 'label'>): EngineParam {
  return {
    group: 'target',
    level: 'basic',
    type: 'string',
    required: false,
    default: null,
    options: null,
    unit: null,
    min: null,
    max: null,
    kind: 'plain',
    help: '',
    ...fields,
  };
}

const option = (value: string, label: string) => ({ value, label });

export const PG_ENGINE: EngineDetail = {
  db_type: 'postgresql',
  name: 'PostgreSQL',
  description: 'Sistema objeto-relacional',
  version_range: '9.6+',
  default_port: 5432,
  drivers: [
    { name: 'psycopg', installed: true },
    { name: 'asyncpg', installed: true },
  ],
  capabilities,
  url_docs: 'https://www.postgresql.org/docs/',
  features: ['Vistas', 'Triggers'],
  driver_package: 'psycopg[binary,pool]',
  install_command: 'pip install psycopg',
  system_requirements: [],
  groups: [
    { code: 'target', label: 'Destino' },
    { code: 'auth', label: 'Credenciales' },
    { code: 'tls', label: 'Cifrado' },
    { code: 'advanced', label: 'Avanzado' },
  ],
  params: [
    param({
      name: 'host',
      label: 'Servidor',
      help: 'Nombre o IP del servidor',
      required: true,
      kind: 'host',
    }),
    param({ name: 'user', label: 'Usuario', group: 'auth', required: true }),
    param({ name: 'password', label: 'Contraseña', group: 'auth', required: true, kind: 'secret' }),
    param({ name: 'database', label: 'Base de datos', required: true }),
    param({ name: 'port', label: 'Puerto', type: 'integer', default: 5432, min: 1, max: 65535 }),
    param({
      name: 'tls_mode',
      label: 'Modo TLS',
      group: 'tls',
      help: 'Cifrado de la conexión',
      default: 'prefer',
      options: [
        option('disable', 'Sin cifrado'),
        option('prefer', 'Cifrar si el servidor lo admite'),
        option('require', 'Cifrar sin validar el certificado'),
        option('verify-ca', 'Cifrar y validar la CA'),
        option('verify-full', 'Cifrar y validar la CA y el nombre del servidor'),
      ],
    }),
    param({
      name: 'application_name',
      label: 'Nombre de la aplicación',
      group: 'advanced',
      level: 'advanced',
    }),
  ],
  rules: [],
};

export const SQLITE_ENGINE: EngineDetail = {
  ...PG_ENGINE,
  db_type: 'sqlite',
  name: 'SQLite',
  default_port: null,
  drivers: [{ name: 'sqlite3', installed: true }],
  capabilities: { ...capabilities, migrate_source: false, migrate_target: false, dump_constraints: false },
  groups: [{ code: 'target', label: 'Destino' }],
  params: [param({ name: 'database', label: 'Fichero de la base de datos', required: true, kind: 'path' })],
};

/** Oracle con las reglas reales de util_bbdd 8: `one_of` de destino, `requires` de thick y `applies_when` de TLS. */
export const ORACLE_ENGINE: EngineDetail = {
  ...PG_ENGINE,
  db_type: 'oracle',
  name: 'Oracle',
  default_port: 1521,
  groups: [
    { code: 'target', label: 'Destino' },
    { code: 'auth', label: 'Credenciales' },
    { code: 'tls', label: 'Cifrado' },
    { code: 'timeouts', label: 'Tiempos' },
    { code: 'driver', label: 'Controlador' },
    { code: 'pool', label: 'Rendimiento' },
  ],
  params: [
    param({ name: 'user', label: 'Usuario', group: 'auth', required: true }),
    param({ name: 'password', label: 'Contraseña', group: 'auth', required: true, kind: 'secret' }),
    param({ name: 'dsn', label: 'DSN', kind: 'host' }),
    param({ name: 'host', label: 'Host', default: 'localhost', kind: 'host' }),
    param({ name: 'service_name', label: 'Nombre de servicio' }),
    param({ name: 'sid', label: 'SID' }),
    param({
      name: 'tls_mode',
      label: 'Modo TLS',
      group: 'tls',
      default: 'disable',
      options: [
        option('disable', 'Sin cifrado'),
        option('verify-ca', 'Cifrar y validar la CA'),
        option('verify-full', 'Cifrar y validar la CA y el nombre del servidor'),
      ],
    }),
    param({
      name: 'connect_timeout',
      label: 'Tiempo de conexión',
      group: 'timeouts',
      type: 'integer',
      unit: 's',
      min: 0,
    }),
    param({
      name: 'oracle_client_mode',
      label: 'Modo del cliente',
      group: 'driver',
      default: 'thin',
      options: [option('thin', 'Thin'), option('thick', 'Thick')],
    }),
    param({ name: 'oracle_client_path', label: 'Ruta de Oracle Client', group: 'driver', kind: 'path' }),
    param({
      name: 'pool_size',
      label: 'Tamaño del pool',
      group: 'pool',
      type: 'integer',
      unit: 'connections',
    }),
  ],
  rules: [
    { kind: 'one_of', params: ['dsn', 'service_name', 'sid'], when: {}, values: [] },
    { kind: 'requires', params: ['oracle_client_path'], when: { oracle_client_mode: 'thick' }, values: [] },
    {
      kind: 'applies_when',
      params: ['tls_mode'],
      when: { oracle_client_mode: 'thin' },
      values: ['verify-ca'],
    },
  ],
};

export const HSQLDB_ENGINE: EngineDetail = {
  ...PG_ENGINE,
  db_type: 'hsqldb',
  name: 'HSQLDB',
  drivers: [{ name: 'jaydebeapi', installed: false }],
  capabilities: {
    ...capabilities,
    async_supported: false,
    migrate_source: false,
    migrate_target: false,
    readiness: false,
    compare: false,
    dump: false,
    dump_constraints: false,
    bulk: false,
  },
};

export const CONNECTION: ConnectionInfo = {
  id: 7,
  name: 'Ventas',
  db_type: 'postgresql',
  description: '',
  params: { host: 'db.corp', user: 'lector', database: 'ventas', port: 5432 },
  has_password: true,
  read_only: true,
  visibility: 'private',
  owner_id: 1,
  owner_username: 'admin',
  editable: true,
  last_test_at: null,
  last_test_ok: null,
  last_test_error: null,
  created_at: '2026-10-20T08:00:00Z',
  updated_at: '2026-10-20T08:00:00Z',
};
