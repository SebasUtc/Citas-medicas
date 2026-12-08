from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import (
    Cita,
    Especialidad,
    Especialista,
    FichaClinica,
    HorarioEspecialista,
    RegistroAuditoria,
    RegistroClinico,
    Usuario,
    VacacionEspecialista,
)


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = ("username", "nombre_completo", "cedula", "rol", "telefono", "email", "is_active")
    list_filter = ("rol", "is_active", "acepta_lopdp")
    search_fields = ("username", "first_name", "last_name", "cedula", "email")
    fieldsets = UserAdmin.fieldsets + (
        (
            "Datos Ecuador y RBAC",
            {
                "fields": (
                    "rol",
                    "cedula",
                    "telefono",
                    "fecha_nacimiento",
                    "acepta_lopdp",
                    "fecha_consentimiento_lopdp",
                )
            },
        ),
    )


@admin.register(Especialidad)
class EspecialidadAdmin(admin.ModelAdmin):
    list_display = ("nombre", "activa")
    list_filter = ("activa",)


class HorarioInline(admin.TabularInline):
    model = HorarioEspecialista
    extra = 1


class VacacionInline(admin.TabularInline):
    model = VacacionEspecialista
    extra = 0


@admin.register(Especialista)
class EspecialistaAdmin(admin.ModelAdmin):
    list_display = ("nombre_profesional", "especialidad", "consultorio", "duracion_cita_minutos", "activo")
    list_filter = ("especialidad", "activo")
    inlines = [HorarioInline, VacacionInline]


@admin.register(Cita)
class CitaAdmin(admin.ModelAdmin):
    list_display = ("codigo_reserva", "fecha", "hora_inicio", "paciente", "especialista", "estado")
    list_filter = ("estado", "fecha", "especialista__especialidad")
    search_fields = ("codigo_reserva", "paciente__cedula", "paciente__first_name", "paciente__last_name")
    readonly_fields = ("codigo_reserva", "creada_en")


class SoloEspecialistaAdminMixin:
    """Impide en Django Admin el acceso al historial clínico a cualquier rol distinto de Especialista."""

    def _es_especialista(self, request):
        return request.user.is_authenticated and getattr(request.user, "rol", None) == Usuario.Rol.ESPECIALISTA

    def has_module_permission(self, request):
        return self._es_especialista(request)

    def has_view_permission(self, request, obj=None):
        return self._es_especialista(request)

    def has_add_permission(self, request):
        return self._es_especialista(request)

    def has_change_permission(self, request, obj=None):
        return self._es_especialista(request)

    def has_delete_permission(self, request, obj=None):
        return self._es_especialista(request)


@admin.register(FichaClinica)
class FichaClinicaAdmin(SoloEspecialistaAdminMixin, admin.ModelAdmin):
    list_display = ("paciente", "actualizado_en")


@admin.register(RegistroClinico)
class RegistroClinicoAdmin(SoloEspecialistaAdminMixin, admin.ModelAdmin):
    list_display = ("ficha_clinica", "especialista", "fecha_atencion")


@admin.register(RegistroAuditoria)
class RegistroAuditoriaAdmin(admin.ModelAdmin):
    list_display = ("fecha_hora", "usuario", "rol_usuario", "ruta", "permitido", "codigo_http")
    list_filter = ("permitido", "codigo_http", "rol_usuario")
    readonly_fields = ("usuario", "rol_usuario", "ruta", "accion", "permitido", "codigo_http", "detalle", "fecha_hora")
