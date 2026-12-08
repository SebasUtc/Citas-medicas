from datetime import date, datetime, time, timedelta
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import (
    Cita,
    Especialista,
    HorarioEspecialista,
    Usuario,
    VacacionEspecialista,
)


def _sumar_minutos(hora: time, minutos: int) -> time:
    base = datetime.combine(date(2000, 1, 1), hora)
    resultado = base + timedelta(minutes=minutos)
    return resultado.time()


def _generar_grilla_horaria(especialista: Especialista, fecha: date) -> list[tuple[time, time]]:
    """Genera los bloques (hora_inicio, hora_fin) según los horarios configurados para el día."""
    horarios = HorarioEspecialista.objects.filter(
        especialista=especialista,
        dia_semana=fecha.weekday(),
        activo=True,
    ).order_by("hora_inicio")

    duracion = timedelta(minutes=especialista.duracion_cita_minutos)
    bloques: list[tuple[time, time]] = []
    for h in horarios:
        cursor = datetime.combine(fecha, h.hora_inicio)
        limite = datetime.combine(fecha, h.hora_fin)
        while cursor + duracion <= limite:
            inicio_t = cursor.time()
            fin_t = (cursor + duracion).time()
            bloques.append((inicio_t, fin_t))
            cursor += duracion
    return bloques


def obtener_disponibilidad_especialista(especialista: Especialista, fecha: date) -> dict:
    """
    Calcula la disponibilidad real de un especialista en una fecha dada (RF-01),
    considerando horarios semanales, vacaciones/bloqueos, hora actual y citas agendadas.
    """
    hoy = timezone.localdate()
    ahora = timezone.localtime().time()

    if not especialista.activo or not especialista.especialidad.activa:
        return {
            "disponible": False,
            "mensaje": "El especialista no se encuentra habilitado para agendamiento.",
            "turnos": [],
            "turnos_libres": [],
        }

    if fecha < hoy:
        return {
            "disponible": False,
            "mensaje": "No es posible consultar ni agendar citas en fechas pasadas.",
            "turnos": [],
            "turnos_libres": [],
        }

    vacacion = VacacionEspecialista.objects.filter(
        especialista=especialista,
        fecha_inicio__lte=fecha,
        fecha_fin__gte=fecha,
    ).first()
    if vacacion:
        return {
            "disponible": False,
            "mensaje": f"El especialista no atiende en esta fecha ({vacacion.motivo}).",
            "turnos": [],
            "turnos_libres": [],
        }

    bloques = _generar_grilla_horaria(especialista, fecha)
    if not bloques:
        dia_nombre = HorarioEspecialista.DiaSemana(fecha.weekday()).label
        return {
            "disponible": False,
            "mensaje": f"El especialista no tiene jornada de atención los días {dia_nombre.lower()}.",
            "turnos": [],
            "turnos_libres": [],
        }

    citas_ocupadas = list(
        Cita.objects.filter(
            especialista=especialista,
            fecha=fecha,
            estado=Cita.Estado.AGENDADA,
        ).values_list("hora_inicio", "hora_fin")
    )

    turnos = []
    turnos_libres = []

    for inicio_t, fin_t in bloques:
        traslape = any(
            inicio_t < c_fin and fin_t > c_inicio
            for c_inicio, c_fin in citas_ocupadas
        )
        pasado = fecha == hoy and inicio_t <= ahora

        if traslape:
            estado_turno = "Ocupado"
            libre = False
        elif pasado:
            estado_turno = "Horario pasado"
            libre = False
        else:
            estado_turno = "Disponible"
            libre = True
            turnos_libres.append(inicio_t.strftime("%H:%M"))

        turnos.append(
            {
                "hora_inicio": inicio_t.strftime("%H:%M"),
                "hora_fin": fin_t.strftime("%H:%M"),
                "libre": libre,
                "estado": estado_turno,
            }
        )

    return {
        "disponible": len(turnos_libres) > 0,
        "mensaje": (
            "Seleccione un turno libre para confirmar su cita."
            if turnos_libres
            else "Todos los turnos de esta fecha se encuentran ocupados o ya transcurrieron."
        ),
        "turnos": turnos,
        "turnos_libres": turnos_libres,
    }


def agendar_cita_en_linea(
    *,
    paciente: Usuario,
    especialista_id: int,
    fecha: date,
    hora_inicio: time,
    motivo_administrativo: str,
) -> Cita:
    """
    Registra una cita en línea con estado 'Agendada' dentro de una transacción atómica,
    bloqueando el turno de inmediato e impidiendo cualquier traslape (RF-01).
    """
    if not paciente or not paciente.is_authenticated or paciente.rol != Usuario.Rol.PACIENTE:
        raise ValidationError("Solo los pacientes registrados pueden agendar citas en línea.")

    motivo = " ".join((motivo_administrativo or "").strip().split())
    if len(motivo) < 5:
        raise ValidationError(
            "Ingrese un motivo breve de consulta (mínimo 5 caracteres)."
        )

    hoy = timezone.localdate()
    ahora = timezone.localtime().time()
    if fecha < hoy:
        raise ValidationError("No es posible agendar citas en fechas pasadas.")

    try:
        with transaction.atomic():
            especialista = (
                Especialista.objects.select_for_update()
                .select_related("usuario", "especialidad")
                .get(pk=especialista_id)
            )

            if not especialista.activo or not especialista.especialidad.activa:
                raise ValidationError("El especialista seleccionado no está disponible.")

            vacacion = VacacionEspecialista.objects.filter(
                especialista=especialista,
                fecha_inicio__lte=fecha,
                fecha_fin__gte=fecha,
            ).first()
            if vacacion:
                raise ValidationError(
                    f"No es posible agendar en esta fecha ({vacacion.motivo})."
                )

            bloques = _generar_grilla_horaria(especialista, fecha)
            bloque_elegido = next(
                ((ini, fin) for ini, fin in bloques if ini == hora_inicio),
                None,
            )
            if not bloque_elegido:
                raise ValidationError(
                    "La hora seleccionada no corresponde a un turno válido del especialista en esa fecha."
                )

            _, hora_fin = bloque_elegido

            if fecha == hoy and hora_inicio <= ahora:
                raise ValidationError(
                    "El horario seleccionado ya transcurrió. Elija una hora futura."
                )

            existe_traslape_especialista = Cita.objects.filter(
                especialista=especialista,
                fecha=fecha,
                estado=Cita.Estado.AGENDADA,
                hora_inicio__lt=hora_fin,
                hora_fin__gt=hora_inicio,
            ).exists()
            if existe_traslape_especialista:
                raise ValidationError(
                    "El turno seleccionado acaba de ser ocupado por otro paciente. "
                    "Por favor seleccione otro horario disponible."
                )

            existe_traslape_paciente = Cita.objects.filter(
                paciente=paciente,
                fecha=fecha,
                estado=Cita.Estado.AGENDADA,
                hora_inicio__lt=hora_fin,
                hora_fin__gt=hora_inicio,
            ).exists()
            if existe_traslape_paciente:
                raise ValidationError(
                    "Usted ya tiene otra cita agendada en esa misma fecha y hora."
                )

            cita = Cita(
                paciente=paciente,
                especialista=especialista,
                fecha=fecha,
                hora_inicio=hora_inicio,
                hora_fin=hora_fin,
                motivo_administrativo=motivo,
                estado=Cita.Estado.AGENDADA,
            )
            cita.full_clean()
            cita.save()
            return cita
    except Especialista.DoesNotExist as exc:
        raise ValidationError("El especialista seleccionado no existe.") from exc
    except IntegrityError as exc:
        raise ValidationError(
            "El horario seleccionado quedó bloqueado por otra reserva simultánea. "
            "Intente con otro turno disponible."
        ) from exc
