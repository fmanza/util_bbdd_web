"""Modelos SQLAlchemy de ``config.db``.

Fase 1: identidad (``users``, ``sessions``, ``audit_log``).
Fase 2: conexiones (``connections``) y allowlist de destinos (``allowlist_entries``).
Fase 3: proyectos (``projects``, ``project_members``, ``project_connections``), ejecuciones (``runs``,
``artifacts``) y latido del worker (``workers``).
Fase 4: caché de metadatos (``metadata_cache``) y queries nombradas (``named_queries``).
Fase 9: ``uploads`` (ficheros CSV/Excel de la carga bulk, ADR-010).
Plantillas de documento: ``document_templates`` (Word y Excel de la documentación, ADR-011).
Almacenamiento administrable: ``app_settings`` y ``users.storage_quota_mb`` (ADR-012).
Roles y permisos: ``roles`` y ``users.role_id`` (ADR-014); la 0017 quita ``users.role`` y ``users.can_*``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    func,
)
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

ColorScheme = Literal["light", "dark", "auto"]
#: Qué ejecuciones propias avisan al terminar (M5, D-10): ninguna, las largas (> 1 min) y los fallos, o todas.
NotifyRuns = Literal["none", "long", "all"]
Visibility = Literal["private", "shared"]
ProjectRole = Literal["owner", "editor", "viewer"]
PROJECT_ROLES: tuple[ProjectRole, ...] = ("owner", "editor", "viewer")
RunStatus = Literal["queued", "running", "succeeded", "failed", "cancelled", "purged"]
TERMINAL_STATUSES: frozenset[str] = frozenset({"succeeded", "failed", "cancelled"})


def utcnow() -> datetime:
    """Instante actual en UTC con zona."""
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator[datetime]):
    """Fecha en UTC: SQLite la guarda sin zona y se devuelve siempre con ``tzinfo=UTC``."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Se esperaba una fecha con zona horaria")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return None if value is None else value.replace(tzinfo=UTC)


class User(Base):
    """Usuario de la aplicación. Se desactiva o, si nada depende de él, se borra (ADR-013): la auditoría conserva su
    nombre en ``audit_log.actor_username``."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("language IN ('es', 'en')", name="language"),
        CheckConstraint("color_scheme IN ('light', 'dark', 'auto')", name="color_scheme"),
        CheckConstraint("notify_runs IN ('none', 'long', 'all')", name="notify_runs"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    display_name: Mapped[str] = mapped_column(String(128))
    password_hash: Mapped[str] = mapped_column(String(255))
    #: Rol con sus permisos (ADR-014). En la BD la columna admite ``NULL`` y no tiene clave foránea (se añadió con
    #: ``ALTER TABLE``), pero siempre tiene valor: lo garantizan ``domain/identity`` y ``delete_role``.
    role_id: Mapped[int] = mapped_column(index=True, nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True)
    #: Cuota propia en MB (ADR-012): ``None`` = la global, ``0`` = sin límite.
    storage_quota_mb: Mapped[int | None] = mapped_column(default=None)
    #: Tema de la interfaz (``light``, ``dark`` o ``auto`` = el del sistema); viaja con la cuenta.
    color_scheme: Mapped[str] = mapped_column(String(8), default="auto", server_default="auto")
    #: Idioma de la interfaz (``es`` o ``en``); viaja con la cuenta.
    language: Mapped[str] = mapped_column(String(5), default="es", server_default="es")
    notify_runs: Mapped[str] = mapped_column(String(8), default="long", server_default="long")
    failed_attempts: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    password_changed_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)

    role: Mapped[Role] = relationship(primaryjoin="foreign(User.role_id) == Role.id", lazy="joined")
    sessions: Mapped[list[UserSession]] = relationship(back_populates="user", passive_deletes=True)

    @property
    def is_admin(self) -> bool:
        """Tiene el rol base «Administrador»."""
        return self.role.builtin == "admin"

    @property
    def permissions(self) -> list[str]:
        """Permisos de su rol, en el orden del catálogo."""
        return self.role.permission_list

    def can(self, permission: str) -> bool:
        """Su rol tiene ``permission``."""
        return permission in self.role.permission_list


class Role(Base):
    """Rol: nombre y permisos del catálogo (ADR-014). Los roles base (``builtin``) no se borran ni cambian de
    permisos; «Administrador» tiene siempre todos."""

    __tablename__ = "roles"
    __table_args__ = (CheckConstraint("builtin IS NULL OR builtin IN ('admin', 'user')", name="builtin"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True)
    builtin: Mapped[str | None] = mapped_column(String(8), unique=True, default=None)
    permissions: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)

    @property
    def permission_list(self) -> list[str]:
        """Permisos efectivos en el orden del catálogo (todos en «Administrador»)."""
        from app.domain.identity.permissions import PERMISSIONS, normalize

        if self.builtin == "admin":
            return list(PERMISSIONS)
        return list(normalize(self.permissions or []))


class UserSession(Base):
    """Sesión de servidor. Solo se guarda el SHA-256 del token; el token viaja en la cookie ``ubw_session``."""

    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime())
    ip: Mapped[str | None] = mapped_column(String(64), default=None)
    user_agent: Mapped[str | None] = mapped_column(String(255), default=None)

    user: Mapped[User] = relationship(back_populates="sessions")


class ApiToken(Base):
    """Token de API personal (M4, ADR-003). Solo se guarda su SHA-256 y los 8 primeros caracteres para reconocerlo.

    Revocarlo borra la fila; la auditoría conserva quién lo creó y quién lo revocó.
    """

    __tablename__ = "api_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(64))
    prefix: Mapped[str] = mapped_column(String(8))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    scopes: Mapped[list[str]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime())
    last_used_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)

    user: Mapped[User] = relationship()


class AuditEntry(Base):
    """Evento de auditoría. ``details`` nunca contiene secretos."""

    __tablename__ = "audit_log"
    __table_args__ = (Index("ix_audit_log_ts", "ts"), Index("ix_audit_log_action", "action"))

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), default=None)
    #: Nombre del actor al registrar el evento: sobrevive al borrado del usuario (ADR-013).
    actor_name: Mapped[str | None] = mapped_column(String(64), default=None)
    action: Mapped[str] = mapped_column(String(64))
    outcome: Mapped[str] = mapped_column(String(16), default="success")
    target_type: Mapped[str | None] = mapped_column(String(32), default=None)
    target_id: Mapped[str | None] = mapped_column(String(64), default=None)
    ip: Mapped[str | None] = mapped_column(String(64), default=None)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)

    actor: Mapped[User | None] = relationship(lazy="joined")

    @property
    def actor_username(self) -> str | None:
        """Usuario que hizo la acción, si lo hay (su nombre guardado si después se borró)."""
        return self.actor.username if self.actor else self.actor_name


class Connection(Base):
    """Conexión a una BD destino.

    ``params`` no contiene secretos; la contraseña va cifrada con Fernet en ``secret_enc`` (ADR-004). Las privadas
    solo las ve su propietario; las compartidas (``shared``, creadas por un admin) las usan todos sin ver el secreto.
    """

    __tablename__ = "connections"
    __table_args__ = (
        UniqueConstraint("owner_id", "name", name="uq_connections_owner_id_name"),
        CheckConstraint("visibility IN ('private', 'shared')", name="visibility"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    db_type: Mapped[str] = mapped_column(String(32))
    description: Mapped[str] = mapped_column(String(500), default="")
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    secret_enc: Mapped[str | None] = mapped_column(Text, default=None)
    visibility: Mapped[str] = mapped_column(String(16), default="private")
    read_only: Mapped[bool] = mapped_column(default=True)
    last_test_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    last_test_ok: Mapped[bool | None] = mapped_column(default=None)
    last_test_error: Mapped[str | None] = mapped_column(String(32), default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)

    owner: Mapped[User] = relationship(lazy="joined")


class AllowlistEntry(Base):
    """Destino permitido para las conexiones salientes (anti-SSRF): red CIDR o nombre de host (``*.dominio``)."""

    __tablename__ = "allowlist_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pattern: Mapped[str] = mapped_column(String(255), unique=True)
    description: Mapped[str] = mapped_column(String(255), default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class Project(Base):
    """Proyecto: agrupa miembros, conexiones con alias y ejecuciones.

    ``owner_id`` es el creador y fija la ruta del workspace (ADR-005); la propiedad efectiva la dan los miembros con
    rol ``owner``.
    """

    __tablename__ = "projects"
    __table_args__ = (UniqueConstraint("owner_id", "name", name="uq_projects_owner_id_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)

    members: Mapped[list[ProjectMember]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )


class ProjectMember(Base):
    """Pertenencia de un usuario a un proyecto con su rol."""

    __tablename__ = "project_members"
    __table_args__ = (CheckConstraint("role IN ('owner', 'editor', 'viewer')", name="role"),)

    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    role: Mapped[str] = mapped_column(String(16))
    added_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    project: Mapped[Project] = relationship(back_populates="members")
    user: Mapped[User] = relationship(lazy="joined")


class ProjectConnection(Base):
    """Conexión asociada a un proyecto con un alias (``origen``, ``destino``…) que usan las ejecuciones."""

    __tablename__ = "project_connections"
    __table_args__ = (UniqueConstraint("project_id", "alias", name="uq_project_connections_project_id_alias"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    connection_id: Mapped[int] = mapped_column(ForeignKey("connections.id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(String(32))
    added_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    connection: Mapped[Connection] = relationship(lazy="joined")


class Run(Base):
    """Ejecución de una operación de util_bbdd (o ``noop``) en un proyecto; la tabla es la cola del worker.

    ``params`` no contiene secretos; las conexiones se referencian por alias del proyecto. ``manifest`` copia
    ``run.json`` y se conserva al purgar.
    """

    __tablename__ = "runs"
    __table_args__ = (
        CheckConstraint("status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled', 'purged')", name="status"),
        Index("ix_runs_project_id_created_at", "project_id", "created_at"),
        Index("ix_runs_status_created_at", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(26), primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    operation: Mapped[str] = mapped_column(String(32))
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="queued")
    phase: Mapped[str | None] = mapped_column(String(16), default=None)
    progress_message: Mapped[str | None] = mapped_column(String(255), default=None)
    progress_pct: Mapped[int | None] = mapped_column(default=None)
    error_code: Mapped[str | None] = mapped_column(String(32), default=None)
    error_message: Mapped[str | None] = mapped_column(String(500), default=None)
    #: Clave y parámetros del fallo (``Msg.to_dict()``, ADR-015): la API lo compone en el idioma de quien consulta.
    error_detail: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    cancel_requested: Mapped[bool] = mapped_column(default=False)
    worker_id: Mapped[str | None] = mapped_column(String(64), default=None)
    heartbeat_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    workspace_path: Mapped[str | None] = mapped_column(String(255), default=None)
    size_bytes: Mapped[int] = mapped_column(default=0)
    manifest: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    relaunched_from: Mapped[str | None] = mapped_column(String(26), default=None)
    #: Nombre de la ejecución guardada cuya programación la lanzó (M3); se conserva aunque se borre.
    schedule_name: Mapped[str | None] = mapped_column(String(100), default=None)

    project: Mapped[Project] = relationship(lazy="joined")
    user: Mapped[User | None] = relationship(lazy="joined")
    artifacts: Mapped[list[Artifact]] = relationship(
        back_populates="run", cascade="all, delete-orphan", passive_deletes=True, order_by="Artifact.path"
    )


class Artifact(Base):
    """Fichero generado por una ejecución (ruta relativa a la carpeta del run)."""

    __tablename__ = "artifacts"
    __table_args__ = (UniqueConstraint("run_id", "path", name="uq_artifacts_run_id_path"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    path: Mapped[str] = mapped_column(String(255))
    kind: Mapped[str] = mapped_column(String(16))
    mime: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(default=0)
    sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    run: Mapped[Run] = relationship(back_populates="artifacts")


class Worker(Base):
    """Latido de un proceso worker (``/api/health`` informa si hay uno vivo)."""

    __tablename__ = "workers"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    pid: Mapped[int] = mapped_column()
    hostname: Mapped[str] = mapped_column(String(255))
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    heartbeat_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class MetadataCache(Base):
    """Snapshot de metadatos de un schema de una conexión (JSON comprimido con zlib); se invalida a mano o al editar
    la conexión."""

    __tablename__ = "metadata_cache"

    connection_id: Mapped[int] = mapped_column(ForeignKey("connections.id", ondelete="CASCADE"), primary_key=True)
    schema: Mapped[str] = mapped_column(String(128), primary_key=True)
    fetched_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    size_bytes: Mapped[int] = mapped_column(default=0)
    payload: Mapped[bytes] = mapped_column(LargeBinary)


class NamedQuery(Base):
    """Query nombrada de solo lectura para un motor (la gestionan los admins).

    ``sql_template`` usa ``{param}`` como util_bbdd (``str.format``); al ejecutar, cada parámetro debe tener forma de
    identificador o número y el SQL final pasa por el guardián de solo lectura.
    """

    __tablename__ = "named_queries"
    __table_args__ = (UniqueConstraint("db_type", "name", name="uq_named_queries_db_type_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    db_type: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(64))
    description: Mapped[str] = mapped_column(String(500), default="")
    sql_template: Mapped[str] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)


class Notification(Base):
    """Aviso dentro de la aplicación para un usuario (M5): por ahora, una ejecución suya que terminó.

    El texto lo compone el frontend con ``kind`` y ``params`` (ADR-015). ``params`` solo lleva operación, proyecto,
    estado, duración y código de error: nada de parámetros ni mensajes. Se purga a los 90 días con la retención.
    """

    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_id_created_at", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(32))
    run_id: Mapped[str | None] = mapped_column(ForeignKey("runs.id", ondelete="SET NULL"), default=None)
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    read_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)


class RunPreset(Base):
    """Ejecución guardada de un proyecto: operación y parámetros con un nombre, para lanzarla de nuevo (M2).

    Solo operaciones con formulario (``OperationSpec.form``): las escrituras en una BD destino exigen su vista previa y
    su confirmación cada vez (regla 6). Los parámetros se validan al guardar y al lanzar; nunca se reescriben solos.
    """

    __tablename__ = "run_presets"
    __table_args__ = (UniqueConstraint("project_id", "name", name="uq_run_presets_project_id_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    operation: Mapped[str] = mapped_column(String(32))
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)

    creator: Mapped[User | None] = relationship(lazy="joined")
    project: Mapped[Project] = relationship()


class RunSchedule(Base):
    """Programación de una ejecución guardada (M3): cada día, semana o mes a una hora de ``timezone``.

    La lanza el worker en nombre de ``owner`` (quien la guardó por última vez). ``next_run_at`` (UTC) es ``None`` si
    está desactivada. ``last_error`` (``Msg.to_dict()``, ADR-015) dice por qué no se lanzó la última vez.
    """

    __tablename__ = "run_schedules"
    __table_args__ = (CheckConstraint("kind IN ('daily', 'weekly', 'monthly')", name="kind"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    preset_id: Mapped[int] = mapped_column(ForeignKey("run_presets.id", ondelete="CASCADE"), unique=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(8))
    time: Mapped[str] = mapped_column(String(5))
    weekday: Mapped[int | None] = mapped_column(default=None)
    day: Mapped[int | None] = mapped_column(default=None)
    timezone: Mapped[str] = mapped_column(String(64))
    enabled: Mapped[bool] = mapped_column(default=True)
    next_run_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None, index=True)
    last_run_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    last_run_id: Mapped[str | None] = mapped_column(ForeignKey("runs.id", ondelete="SET NULL"), default=None)
    last_error: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True), default=None)
    consecutive_failures: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)

    preset: Mapped[RunPreset] = relationship(lazy="joined")
    owner: Mapped[User] = relationship(lazy="joined")


class Upload(Base):
    """Fichero CSV o Excel subido a un proyecto para la carga bulk (ADR-010).

    Se guarda en ``users/<owner>/projects/<id>/uploads/<id>.<ext>`` (``path``, relativo al workspace): el nombre del
    usuario solo se muestra (``filename``), nunca forma parte de la ruta. Se borra con el proyecto o por retención.
    """

    __tablename__ = "uploads"

    id: Mapped[str] = mapped_column(String(26), primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), default=None)
    filename: Mapped[str] = mapped_column(String(255))
    kind: Mapped[str] = mapped_column(String(8))
    path: Mapped[str] = mapped_column(String(255))
    size_bytes: Mapped[int] = mapped_column(default=0)
    sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    user: Mapped[User | None] = relationship()


class DocumentTemplate(Base):
    """Plantilla Word o Excel de la documentación (ADR-011): global (``project_id`` nulo, la gestionan los admins) o
    de un proyecto (la gestionan sus editores).

    Se guarda en ``templates/<id>.<ext>`` (global) o en ``users/<owner>/projects/<id>/templates/<id>.<ext>``
    (``path``, relativo al workspace): el nombre del usuario solo se muestra. ``table_styles`` son los estilos de
    tabla que se pueden elegir (los de la plantilla en Word, los predefinidos en Excel); ``table_style``, el elegido.
    """

    __tablename__ = "document_templates"

    id: Mapped[str] = mapped_column(String(26), primary_key=True)
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True, default=None
    )
    kind: Mapped[str] = mapped_column(String(8))
    name: Mapped[str] = mapped_column(String(100))
    filename: Mapped[str] = mapped_column(String(255))
    path: Mapped[str] = mapped_column(String(255))
    size_bytes: Mapped[int] = mapped_column(default=0)
    sha256: Mapped[str] = mapped_column(String(64))
    table_style: Mapped[str | None] = mapped_column(String(100), default=None)
    table_styles: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)

    user: Mapped[User | None] = relationship()


#: Nombre único por ámbito (global = 0) y tipo, sin distinguir mayúsculas (migración 0009).
Index(
    "uq_document_templates_scope_kind_name",
    func.coalesce(DocumentTemplate.project_id, 0),
    DocumentTemplate.kind,
    func.lower(DocumentTemplate.name),
    unique=True,
)


class AppSetting(Base):
    """Ajuste que un admin cambia desde la web (ADR-012, ADR-017, ADR-018); sin fila, vale la variable ``UBW_*``.

    Solo admite las claves de los grupos administrables que reúne ``domain/admin_settings.py`` y la de «Aplicar ahora»
    (no es un almacén genérico ni guarda secretos).
    """

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), default=None)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)
