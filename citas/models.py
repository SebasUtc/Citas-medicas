import uuid
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone

from .encryption import EncryptedCharField, EncryptedTextField
from .validators import (
    validar_cedula_ecuador,
    validar_fecha_cita_no_pasada,
    validar_fecha_nacimiento,
    validar_nombre_persona,
    validar_telefono_ecuador,
)


class Usuario(AbstractUser):
    """Usuario del centro médico con control de acceso basado en roles (RBAC)."""

    class Rol(models.TextChoices):
        PACIENTE = "PACIENTE", "Paciente"
        ESPECIALISTA = "ESPECIALISTA", "Especialista"
        RECEPCIONISTA = "RECEPCIONISTA", "Recepcionista"
        ADMIN = "ADMIN", "Administrador"

    email = models.EmailField("Correo electrónico", unique=True)
    first_name = models.CharField(
        "Nombres", max_length=150, validators=[validar_nombre_persona]
    )
    last_name = models.CharField(
        "Apellidos", max_length=150, validators=[validar_nombre_persona]
    )
    rol = models.CharField(
        "Rol en el sistema",
        max_length=20,
        choices=Rol.choices,
        default=Rol.PACIENTE,
    )
    cedula = models.CharField(
        "Cédula de identidad (Ecuador)",
        max_length=10,
        unique=True,
        validators=[validar_cedula_ecuador],
    )
    telefono = models.CharField(
        "Teléfono",
        max_length=13,
        validators=[validar_telefono_ecuador],
    )
    fecha_nacimiento = models.DateField(
        "Fecha de nacimiento",
        null=True,
        blank=True,
        validators=[validar_fecha_nacimiento],
    )
    acepta_lopdp = models.BooleanField(
        "Consentimiento LOPDP Ecuador",
        default=False,
    )
    fecha_consentimiento_lopdp = models.DateTimeField(
        "Fecha de consentimiento LOPDP",
        null=True,
        blank=True,
    )

    REQUIRED_FIELDS = ["email", "cedula", "first_name", "last_name", "telefono"]

    class Meta:
        verbose_name = "Usuario"
        verbose_name_plural = "Usuarios"
        ordering = ["last_name", "first_name"]

    @property
    def nombre_completo(self) -> str:
        return f"{self.first_name} {self.last_name}".strip() or self.username

    @property
    def es_paciente(self) -> bool:
        return self.rol == self.Rol.PACIENTE

    @property
    def es_especialista(self) -> bool:
        return self.rol == self.Rol.ESPECIALISTA

    @property
    def es_recepcionista(self) -> bool:
        return self.rol == self.Rol.RECEPCIONISTA

    def __str__(self) -> str:
        return f"{self.nombre_completo} ({self.get_rol_display()} - {self.cedula})"


class Especialidad(models.Model):
    """Especialidad médica ofrecida por el centro."""

    nombre = models.CharField("Nombre de la especialidad", max_length=100, unique=True)
    descripcion = models.TextField("Descripción", blank=True)
    activa = models.BooleanField("Activa", default=True)

    class Meta:
        verbose_name = "Especialidad"
        verbose_name_plural = "Especialidades"
        ordering = ["nombre"]

    def __str__(self) -> str:
        return self.nombre


class Especialista(models.Model):
    """Perfil médico de cada uno de los especialistas del centro."""

    usuario = models.OneToOneField(
        Usuario,
        on_delete=models.CASCADE,
        related_name="perfil_especialista",
        limit_choices_to={"rol": Usuario.Rol.ESPECIALISTA},
    )
    especialidad = models.ForeignKey(
        Especialidad,
        on_delete=models.PROTECT,
        related_name="especialistas",
    )
    registro_acess = models.CharField(
        "Registro ACESS / SENESCYT",
        max_length=40,
        blank=True,
    )
    consultorio = models.CharField("Consultorio", max_length=50, default="Consultorio 1")
    duracion_cita_minutos = models.PositiveSmallIntegerField(
        "Duración estándar de cita (min)",
        default=30,
    )
    activo = models.BooleanField("Disponible para agendamiento", default=True)

    class Meta:
        verbose_name = "Especialista"
        verbose_name_plural = "Especialistas"
        ordering = ["especialidad__nombre", "usuario__last_name"]

    @property
    def nombre_profesional(self) -> str:
        return self.usuario.nombre_completo

    def __str__(self) -> str:
        return f"{self.nombre_profesional} — {self.especialidad.nombre}"


class HorarioEspecialista(models.Model):
    """Jornada laboral semanal por especialista para calcular disponibilidad real."""

    class DiaSemana(models.IntegerChoices):
        LUNES = 0, "Lunes"
        MARTES = 1, "Martes"
        MIERCOLES = 2, "Miércoles"
        JUEVES = 3, "Jueves"
        VIERNES = 4, "Viernes"
        SABADO = 5, "Sábado"
        DOMINGO = 6, "Domingo"

    especialista = models.ForeignKey(
        Especialista,
        on_delete=models.CASCADE,
        related_name="horarios",
    )
    dia_semana = models.IntegerField("Día de la semana", choices=DiaSemana.choices)
    hora_inicio = models.TimeField("Hora de inicio")
    hora_fin = models.TimeField("Hora de fin")
    activo = models.BooleanField("Horario vigente", default=True)

    class Meta:
        verbose_name = "Horario de especialista"
        verbose_name_plural = "Horarios de especialistas"
        ordering = ["especialista", "dia_semana", "hora_inicio"]
        constraints = [
            models.UniqueConstraint(
                fields=["especialista", "dia_semana", "hora_inicio"],
                name="unique_horario_especialista_dia_inicio",
            )
        ]

    def clean(self):
        super().clean()
        if self.hora_inicio and self.hora_fin and self.hora_inicio >= self.hora_fin:
            raise ValidationError(
                "La hora de inicio del turno debe ser anterior a la hora de fin."
            )

    def __str__(self) -> str:
        return (
            f"{self.especialista.nombre_profesional} - "
            f"{self.get_dia_semana_display()} {self.hora_inicio:%H:%M}-{self.hora_fin:%H:%M}"
        )


class VacacionEspecialista(models.Model):
    """Períodos de vacaciones o bloqueos de agenda por especialista."""

    especialista = models.ForeignKey(
        Especialista,
        on_delete=models.CASCADE,
        related_name="vacaciones",
    )
    fecha_inicio = models.DateField("Fecha de inicio")
    fecha_fin = models.DateField("Fecha de fin")
    motivo = models.CharField(
        "Motivo del bloqueo",
        max_length=150,
        default="Vacaciones programadas",
    )

    class Meta:
        verbose_name = "Vacación / Bloqueo de especialista"
        verbose_name_plural = "Vacaciones / Bloqueos de especialistas"
        ordering = ["fecha_inicio"]

    def clean(self):
        super().clean()
        if self.fecha_inicio and self.fecha_fin and self.fecha_inicio > self.fecha_fin:
            raise ValidationError(
                "La fecha de inicio no puede ser posterior a la fecha de fin."
            )

    def __str__(self) -> str:
        return (
            f"{self.especialista.nombre_profesional}: "
            f"{self.fecha_inicio} al {self.fecha_fin} ({self.motivo})"
        )


class Cita(models.Model):
    """Cita médica agendada en línea (RF-01) con bloqueo único de turno."""

    class Estado(models.TextChoices):
        AGENDADA = "AGENDADA", "Agendada"

    codigo_reserva = models.CharField(
        "Código de reserva",
        max_length=20,
        unique=True,
        editable=False,
    )
    paciente = models.ForeignKey(
        Usuario,
        on_delete=models.PROTECT,
        related_name="citas_paciente",
        limit_choices_to={"rol": Usuario.Rol.PACIENTE},
    )
    especialista = models.ForeignKey(
        Especialista,
        on_delete=models.PROTECT,
        related_name="citas_especialista",
    )
    fecha = models.DateField("Fecha de la cita", validators=[validar_fecha_cita_no_pasada])
    hora_inicio = models.TimeField("Hora de inicio")
    hora_fin = models.TimeField("Hora de fin")
    motivo_administrativo = models.CharField(
        "Motivo de la cita",
        max_length=255,
    )
    estado = models.CharField(
        "Estado",
        max_length=20,
        choices=Estado.choices,
        default=Estado.AGENDADA,
    )
    creada_en = models.DateTimeField("Fecha de registro", auto_now_add=True)

    class Meta:
        verbose_name = "Cita médica"
        verbose_name_plural = "Citas médicas"
        ordering = ["fecha", "hora_inicio"]
        constraints = [
            models.UniqueConstraint(
                fields=["especialista", "fecha", "hora_inicio"],
                condition=Q(estado="AGENDADA"),
                name="unique_cita_especialista_turno_agendada",
            ),
            models.UniqueConstraint(
                fields=["paciente", "fecha", "hora_inicio"],
                condition=Q(estado="AGENDADA"),
                name="unique_cita_paciente_turno_agendada",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self.codigo_reserva:
            prefijo = timezone.localdate().strftime("%y%m%d")
            self.codigo_reserva = f"CIT-{prefijo}-{uuid.uuid4().hex[:6].upper()}"
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        if self.hora_inicio and self.hora_fin and self.hora_inicio >= self.hora_fin:
            raise ValidationError("La hora de inicio debe ser menor a la hora de fin.")

    def __str__(self) -> str:
        return (
            f"{self.codigo_reserva} | {self.fecha} {self.hora_inicio:%H:%M} | "
            f"{self.paciente.nombre_completo} -> {self.especialista.nombre_profesional} "
            f"[{self.get_estado_display()}]"
        )


class FichaClinica(models.Model):
    """
    Ficha clínica confidencial del paciente (RNF-01).
    Todos los campos clínicos se almacenan cifrados en reposo y son visibles
    exclusivamente para el rol Especialista.
    """

    paciente = models.OneToOneField(
        Usuario,
        on_delete=models.CASCADE,
        related_name="ficha_clinica",
        limit_choices_to={"rol": Usuario.Rol.PACIENTE},
    )
    grupo_sanguineo = EncryptedCharField(
        "Grupo sanguíneo",
        max_length=20,
        blank=True,
        default="",
    )
    alergias = EncryptedTextField(
        "Alergias conocidas",
        blank=True,
        default="",
    )
    antecedentes_personales = EncryptedTextField(
        "Antecedentes patológicos personales",
        blank=True,
        default="",
    )
    antecedentes_familiares = EncryptedTextField(
        "Antecedentes familiares",
        blank=True,
        default="",
    )
    medicacion_habitual = EncryptedTextField(
        "Medicación habitual",
        blank=True,
        default="",
    )
    actualizado_en = models.DateTimeField("Última actualización", auto_now=True)

    class Meta:
        verbose_name = "Ficha clínica confidencial"
        verbose_name_plural = "Fichas clínicas confidenciales"

    def __str__(self) -> str:
        return f"Ficha clínica protegida — {self.paciente.nombre_completo}"


class RegistroClinico(models.Model):
    """
    Nota de evolución o atención clínica cifrada (RNF-01).
    Acceso restringido estrictamente al especialista.
    """

    ficha_clinica = models.ForeignKey(
        FichaClinica,
        on_delete=models.CASCADE,
        related_name="registros",
    )
    especialista = models.ForeignKey(
        Especialista,
        on_delete=models.PROTECT,
        related_name="registros_clinicos",
    )
    cita = models.ForeignKey(
        Cita,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="registros_clinicos",
    )
    fecha_atencion = models.DateTimeField("Fecha de atención", default=timezone.now)
    sintomas = EncryptedTextField("Síntomas / Motivo clínico")
    diagnostico = EncryptedTextField("Diagnóstico clínico (CIE-10 / Evaluación)")
    plan_tratamiento = EncryptedTextField("Plan terapéutico y prescripción")
    notas_confidenciales = EncryptedTextField(
        "Observaciones reservadas del especialista",
        blank=True,
        default="",
    )
    creado_en = models.DateTimeField("Registrado el", auto_now_add=True)

    class Meta:
        verbose_name = "Registro clínico"
        verbose_name_plural = "Registros clínicos"
        ordering = ["-fecha_atencion"]

    def __str__(self) -> str:
        return (
            f"Evolución {self.fecha_atencion:%Y-%m-%d} — "
            f"{self.ficha_clinica.paciente.nombre_completo}"
        )


class RegistroAuditoria(models.Model):
    """Bitácora de auditoría de accesos permitidos y bloqueos HTTP 403 (RNF-01)."""

    usuario = models.ForeignKey(
        Usuario,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="auditorias",
    )
    rol_usuario = models.CharField("Rol al momento del intento", max_length=20, blank=True)
    ruta = models.CharField("Ruta solicitada", max_length=255)
    accion = models.CharField("Acción", max_length=120)
    permitido = models.BooleanField("Acceso permitido")
    codigo_http = models.PositiveSmallIntegerField("Código HTTP")
    detalle = models.CharField("Detalle", max_length=255, blank=True)
    fecha_hora = models.DateTimeField("Fecha y hora", auto_now_add=True)

    class Meta:
        verbose_name = "Registro de auditoría"
        verbose_name_plural = "Registros de auditoría"
        ordering = ["-fecha_hora"]

    def __str__(self) -> str:
        estado = "PERMITIDO" if self.permitido else f"BLOQUEADO ({self.codigo_http})"
        return f"[{estado}] {self.ruta} — {self.rol_usuario or 'Anónimo'}"
