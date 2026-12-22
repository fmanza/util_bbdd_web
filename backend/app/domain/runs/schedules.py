"""Ejecuciones programadas (M3 de las mejoras opcionales; decisiones D-3 a D-6).

Una programación lanza una ejecución guardada (M2) cada día, semana o mes, a una hora de una zona horaria. Solo hay
una por ejecución guardada, así que hereda su límite: nada que escriba en una BD destino (regla 6).

El worker llama a :func:`fire_due` en cada vuelta. Cada disparo:

* se reserva con ``UPDATE ... WHERE next_run_at = :visto``: con varios workers solo lo gana uno;
* se lanza con :func:`app.domain.runs.presets.launch` en nombre de ``owner`` (quien la guardó por última vez), con las
  mismas reglas que a mano: usuario activo, ``editor`` del proyecto, parámetros válidos, cola y cuota;
* con la cola del usuario llena (varias programaciones a la misma hora) se reintenta en cada vuelta durante
  :data:`GRACE`, sin contar como fallo;
* se omite, sin contar como fallo, si la ejecución anterior sigue activa o si pasa de :data:`GRACE` de retraso (worker
  parado, cola llena): los disparos perdidos no se recuperan (D-6).

Tras :data:`MAX_FAILURES` lanzamientos fallidos seguidos se desactiva y se avisa a ``owner``. Una ejecución que se lanza
y falla después no cuenta: de eso ya avisa M5.
"""

from __future__ import annotations

import logging
from calendar import monthrange
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from functools import lru_cache
from typing import Any, Final, Literal
from zoneinfo import ZoneInfo, available_timezones

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError, field_error
from app.db.models import Run, RunPreset, RunSchedule, User, utcnow
from app.domain import notifications
from app.domain.identity import audit
from app.domain.identity.audit import AuditAction, RequestContext
from app.domain.projects.errors import ProjectForbiddenError, ProjectNotFoundError
from app.domain.projects.service import Membership, get_membership
from app.domain.runs import presets
from app.domain.runs.errors import (
    QuotaExceededError,
    ScheduleConflictError,
    ScheduleNotFoundError,
    ScheduleSpecError,
    TooManyRunsError,
)
from app.i18n import Msg

logger = logging.getLogger(__name__)

Kind = Literal["daily", "weekly", "monthly"]

#: Un disparo atrasado más que esto se omite; con menos (un reinicio del worker, la cola llena) se lanza igual.
GRACE: Final = timedelta(hours=1)
#: Lanzamientos fallidos seguidos que desactivan la programación (D-6).
MAX_FAILURES: Final = 3
#: Estados de una ejecución que aún ocupa la programación.
_ACTIVE: Final = ("queued", "running")


@dataclass(frozen=True)
class Spec:
    """Cuándo se lanza: ``weekday`` (0 = lunes) solo con ``weekly``; ``day`` (1-31) solo con ``monthly``."""

    kind: Kind
    time: str
    timezone: str
    weekday: int | None = None
    day: int | None = None


@lru_cache(maxsize=1)
def timezones() -> frozenset[str]:
    """Zonas IANA admitidas."""
    return frozenset(available_timezones())


def check_spec(spec: Spec) -> None:
    """Coherencia de la periodicidad (los rangos de cada campo los valida el esquema de la API).

    Raises:
        ScheduleSpecError: Zona desconocida, o ``weekday``/``day`` ausente o de otra periodicidad (422).
    """
    errors = []
    if spec.timezone not in timezones():
        errors.append(field_error("timezone", Msg("schedules.unknown_timezone")))
    if (spec.weekday is not None) != (spec.kind == "weekly"):
        errors.append(field_error("weekday", Msg("schedules.weekday_only_weekly")))
    if (spec.day is not None) != (spec.kind == "monthly"):
        errors.append(field_error("day", Msg("schedules.day_only_monthly")))
    if errors:
        raise ScheduleSpecError(errors=errors)


def _dates(spec: Spec, start: date) -> list[date]:
    """Fechas candidatas desde ``start`` (incluida); bastan dos periodos para que una quede después de ahora."""
    if spec.kind == "daily":
        return [start + timedelta(days=n) for n in range(3)]
    if spec.kind == "weekly":
        first = start + timedelta(days=((spec.weekday or 0) - start.weekday()) % 7)
        return [first, first + timedelta(days=7)]
    found = []
    year, month = start.year, start.month
    for _ in range(3):
        found.append(date(year, month, min(spec.day or 1, monthrange(year, month)[1])))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return found


def next_run(spec: Spec, after: datetime) -> datetime:
    """Primer disparo posterior a ``after``, en UTC.

    Un mes sin el día pedido usa su último día. En los cambios de hora, una hora que no existe se lanza a la
    equivalente tras el salto (02:30 → 03:30) y una repetida solo la primera vez.
    """
    zone = ZoneInfo(spec.timezone)
    at = time.fromisoformat(spec.time)
    for day in _dates(spec, after.astimezone(zone).date()):
        moment = datetime.combine(day, at, tzinfo=zone).astimezone(UTC)
        if moment > after:
            return moment
    raise AssertionError("Sin disparo siguiente")  # inalcanzable: hay al menos un periodo completo por delante


def spec_of(schedule: RunSchedule) -> Spec:
    kind: Any = schedule.kind  # validado por el CHECK de la columna
    return Spec(kind, schedule.time, schedule.timezone, schedule.weekday, schedule.day)


# --- alta, cambio y baja -----------------------------------------------------------------------------------------


def _require_editor(membership: Membership) -> None:
    if not membership.can("editor"):
        raise ProjectForbiddenError()


def list_schedules(db: Session, membership: Membership) -> list[RunSchedule]:
    """Programaciones del proyecto, por nombre de su ejecución guardada."""
    query = (
        select(RunSchedule)
        .join(RunPreset, RunPreset.id == RunSchedule.preset_id)
        .where(RunPreset.project_id == membership.project.id)
        .order_by(RunPreset.name)
    )
    return list(db.scalars(query).all())


def get_schedule(db: Session, membership: Membership, schedule_id: int) -> RunSchedule:
    """La programación ``schedule_id`` del proyecto.

    Raises:
        ScheduleNotFoundError: No existe o es de otro proyecto (404, sin revelar cuál).
    """
    schedule = db.get(RunSchedule, schedule_id)
    if schedule is None or schedule.preset.project_id != membership.project.id:
        raise ScheduleNotFoundError()
    return schedule


def _apply(schedule: RunSchedule, spec: Spec, *, enabled: bool, owner: User) -> None:
    """Fija la periodicidad y empieza de cero: próxima, fallos y último error."""
    schedule.kind, schedule.time, schedule.timezone = spec.kind, spec.time, spec.timezone
    schedule.weekday, schedule.day = spec.weekday, spec.day
    schedule.enabled = enabled
    schedule.owner_id = owner.id
    schedule.next_run_at = next_run(spec, utcnow()) if enabled else None
    schedule.consecutive_failures = 0
    schedule.last_error = None


def _audit(
    db: Session, action: str, schedule: RunSchedule, project_id: int, *, actor_id: int | None, ctx: RequestContext
) -> None:
    spec = spec_of(schedule)
    audit.record(
        db, action=action, ctx=ctx, actor_id=actor_id, target_type="run_schedule", target_id=str(schedule.id),
        details={
            "project_id": project_id, "preset_id": schedule.preset_id, "kind": spec.kind, "time": spec.time,
            "weekday": spec.weekday, "day": spec.day, "timezone": spec.timezone, "enabled": schedule.enabled,
        },
    )  # fmt: skip


def create_schedule(
    db: Session, user: User, membership: Membership, *, preset_id: int, spec: Spec, enabled: bool, ctx: RequestContext
) -> RunSchedule:
    """Programa una ejecución guardada del proyecto.

    Raises:
        ProjectForbiddenError: Rol inferior a ``editor`` (403).
        PresetNotFoundError: La ejecución guardada no existe o es de otro proyecto (404).
        ScheduleConflictError: Ya tiene programación (409).
        ScheduleSpecError: Periodicidad o zona no válidas (422).
    """
    _require_editor(membership)
    preset = presets.get_preset(db, membership, preset_id)
    check_spec(spec)
    schedule = RunSchedule(preset_id=preset.id)
    _apply(schedule, spec, enabled=enabled, owner=user)
    db.add(schedule)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise ScheduleConflictError() from None
    _audit(db, AuditAction.PROJECT_SCHEDULE_CREATE, schedule, membership.project.id, actor_id=user.id, ctx=ctx)
    db.commit()
    db.refresh(schedule)
    return schedule


def update_schedule(
    db: Session,
    user: User,
    membership: Membership,
    schedule: RunSchedule,
    *,
    spec: Spec | None,
    enabled: bool | None,
    ctx: RequestContext,
) -> RunSchedule:
    """Cambia la periodicidad y/o la activa o desactiva; pasa a lanzarse en nombre de ``user``.

    Raises:
        ProjectForbiddenError, ScheduleSpecError: Como al crear.
    """
    _require_editor(membership)
    spec = spec or spec_of(schedule)
    check_spec(spec)
    _apply(schedule, spec, enabled=schedule.enabled if enabled is None else enabled, owner=user)
    _audit(db, AuditAction.PROJECT_SCHEDULE_UPDATE, schedule, membership.project.id, actor_id=user.id, ctx=ctx)
    db.commit()
    db.refresh(schedule)
    return schedule


def delete_schedule(
    db: Session, user: User, membership: Membership, schedule: RunSchedule, *, ctx: RequestContext
) -> None:
    """Quita la programación; la ejecución guardada y las que lanzó se quedan.

    Raises:
        ProjectForbiddenError: Rol inferior a ``editor`` (403).
    """
    _require_editor(membership)
    _audit(db, AuditAction.PROJECT_SCHEDULE_DELETE, schedule, membership.project.id, actor_id=user.id, ctx=ctx)
    db.delete(schedule)
    db.commit()


# --- disparo (worker) --------------------------------------------------------------------------------------------


def _claim(db: Session, schedule: RunSchedule, now: datetime) -> bool:
    """Avanza ``next_run_at`` si nadie lo ha hecho ya; ``False``: el disparo es de otro worker o ya no procede."""
    result = db.execute(
        update(RunSchedule)
        .where(
            RunSchedule.id == schedule.id, RunSchedule.enabled.is_(True),
            RunSchedule.next_run_at == schedule.next_run_at,
        )
        .values(next_run_at=next_run(spec_of(schedule), now), updated_at=RunSchedule.updated_at)
        .execution_options(synchronize_session=False)
    )  # fmt: skip
    db.commit()
    return bool(getattr(result, "rowcount", 0))


def _is_active(db: Session, run_id: str | None) -> bool:
    return run_id is not None and db.scalar(select(Run.status).where(Run.id == run_id)) in _ACTIVE


def _launch(db: Session, schedule: RunSchedule, *, settings: Settings, ctx: RequestContext) -> Run:
    """Lanza en nombre de ``owner``, con los permisos que tiene ahora.

    El motivo de un fallo lo lee cualquier miembro: los que hablan de «tu rol» o «tu cuota» se cambian por otros que
    nombran a ``owner``.
    """
    owner = schedule.owner
    name = owner.username
    if not owner.is_active:
        raise ScheduleSpecError(Msg("schedules.owner_inactive", username=name))
    try:
        membership = get_membership(db, owner, schedule.preset.project_id, "editor")
        return presets.launch(
            db, owner, membership, schedule.preset, settings=settings, ctx=ctx, schedule_id=schedule.id
        )
    except ProjectNotFoundError:
        raise ScheduleSpecError(Msg("schedules.owner_not_member", username=name)) from None
    except ProjectForbiddenError:
        raise ScheduleSpecError(Msg("schedules.owner_not_editor", username=name)) from None
    except QuotaExceededError:
        raise ScheduleSpecError(Msg("schedules.owner_quota", username=name)) from None


def _wait(db: Session, schedule: RunSchedule, *, reserved: datetime | None, planned: datetime) -> None:
    """Con la cola llena, devuelve el disparo para la próxima vuelta, salvo que alguien la haya cambiado entretanto."""
    db.execute(
        update(RunSchedule)
        .where(
            RunSchedule.id == schedule.id, RunSchedule.enabled.is_(True), RunSchedule.next_run_at == reserved,
        )
        .values(
            next_run_at=planned, updated_at=RunSchedule.updated_at,
            last_error=Msg("schedules.queue_full", username=schedule.owner.username).to_dict(),
        )
        .execution_options(synchronize_session=False)
    )  # fmt: skip
    db.commit()


def _failed(db: Session, schedule_id: int, reason: Msg, *, ctx: RequestContext) -> None:
    """Anota un lanzamiento fallido; al tercero seguido desactiva la programación, lo audita y avisa a ``owner``."""
    schedule = db.get(RunSchedule, schedule_id, populate_existing=True)
    if schedule is None:
        return
    schedule.last_error = Msg("schedules.not_launched", reason=reason).to_dict()
    schedule.consecutive_failures += 1
    if schedule.consecutive_failures >= MAX_FAILURES:
        schedule.enabled = False
        schedule.next_run_at = None
        _audit(db, AuditAction.PROJECT_SCHEDULE_DISABLE, schedule, schedule.preset.project_id, actor_id=None, ctx=ctx)
        notifications.notify_schedule_disabled(db, schedule)
    db.commit()


def _fire(db: Session, schedule_id: int, *, now: datetime, settings: Settings, ctx: RequestContext) -> Run | None:
    schedule = db.get(RunSchedule, schedule_id, populate_existing=True)
    if schedule is None or schedule.next_run_at is None or schedule.next_run_at > now:
        return None
    planned = schedule.next_run_at
    if not _claim(db, schedule, now):
        return None
    schedule = db.get(RunSchedule, schedule_id, populate_existing=True)
    if schedule is None:  # borrada justo después de reservar el disparo
        return None
    reserved = schedule.next_run_at
    skipped = None
    if now - planned > GRACE:
        skipped = Msg("schedules.missed")
    elif _is_active(db, schedule.last_run_id):
        skipped = Msg("schedules.previous_active")
    if skipped is not None:
        schedule.last_error = skipped.to_dict()
        db.commit()
        logger.info("Disparo omitido", extra={"schedule_id": schedule_id, "reason": skipped.key})
        return None
    try:
        run = _launch(db, schedule, settings=settings, ctx=ctx)
    except TooManyRunsError:
        db.rollback()
        _wait(db, schedule, reserved=reserved, planned=planned)
        return None
    except AppError as exc:
        db.rollback()
        _failed(db, schedule_id, exc.detail or exc.title, ctx=ctx)
        logger.warning("Programación no lanzada", extra={"schedule_id": schedule_id, "code": exc.error_code})
        return None
    schedule.last_run_id, schedule.last_run_at = run.id, now
    schedule.last_error, schedule.consecutive_failures = None, 0
    db.commit()
    logger.info("Programación lanzada", extra={"schedule_id": schedule_id, "run_id": run.id})
    return run


def fire_due(db: Session, *, settings: Settings, ctx: RequestContext, now: datetime | None = None) -> list[str]:
    """Lanza las programaciones cuya hora ha llegado; devuelve las ejecuciones encoladas.

    Un fallo inesperado en una cuenta como lanzamiento fallido y no impide las demás.
    """
    now = now or utcnow()
    due = db.scalars(
        select(RunSchedule.id)
        .where(RunSchedule.enabled.is_(True), RunSchedule.next_run_at <= now)
        .order_by(RunSchedule.next_run_at, RunSchedule.id)
    ).all()
    launched = []
    for schedule_id in due:
        try:
            run = _fire(db, schedule_id, now=now, settings=settings, ctx=ctx)
        except Exception:
            db.rollback()
            logger.exception("Fallo inesperado en una programación", extra={"schedule_id": schedule_id})
            _failed(db, schedule_id, Msg("schedules.unexpected"), ctx=ctx)
            continue
        if run is not None:
            launched.append(run.id)
    return launched
