from datetime import date, timedelta
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.decorators.http import require_GET

from .decorators import rol_requerido
from .forms import (
    AgendarCitaForm,
    FichaClinicaForm,
    LoginIdentificadorForm,
    RegistroClinicoForm,
    RegistroPacienteForm,
)
from .models import (
    Cita,
    Especialista,
    FichaClinica,
    RegistroAuditoria,
    RegistroClinico,
    Usuario,
    VacacionEspecialista,
)
from .services import agendar_cita_en_linea, obtener_disponibilidad_especialista


def home(request):
    """Página principal del Centro Médico con directorio de los 6 especialistas."""
    especialistas = (
        Especialista.objects.filter(activo=True, especialidad__activa=True)
        .select_related("usuario", "especialidad")
        .prefetch_related("horarios")
        .order_by("especialidad__nombre", "usuario__last_name")
    )
    return render(
        request,
        "citas/home.html",
        {
            "especialistas": especialistas,
        },
    )


def registro_paciente(request):
    """Registro en línea de nuevos pacientes con validaciones de Ecuador y LOPDP."""
    if request.user.is_authenticated:
        return redirect("citas:redireccion_rol")

    if request.method == "POST":
        form = RegistroPacienteForm(request.POST)
        if form.is_valid():
            usuario = form.save()
            login(request, usuario, backend="citas.backends.IdentificadorBackend")
            messages.success(
                request,
                f"Bienvenido/a, {usuario.nombre_completo}. Su cuenta fue creada correctamente.",
            )
            return redirect("citas:agendar_cita")
    else:
        form = RegistroPacienteForm()

    return render(request, "citas/auth/registro.html", {"form": form})


class LoginClinicaView(LoginView):
    """Inicio de sesión con cédula ecuatoriana o correo electrónico."""

    template_name = "citas/auth/login.html"
    authentication_form = LoginIdentificadorForm
    redirect_authenticated_user = True

    def get_success_url(self):
        next_url = self.get_redirect_url()
        if next_url:
            return next_url
        return str(reverse_lazy("citas:redireccion_rol"))


class LogoutClinicaView(LogoutView):
    """Cierre de sesión seguro."""

    next_page = reverse_lazy("citas:home")


@login_required
def redireccion_rol(request):
    """Redirige a cada usuario a su módulo correspondiente según su rol RBAC."""
    rol = request.user.rol
    if rol == Usuario.Rol.PACIENTE:
        return redirect("citas:agendar_cita")
    if rol == Usuario.Rol.RECEPCIONISTA:
        return redirect("citas:agenda_recepcion")
    if rol == Usuario.Rol.ESPECIALISTA:
        return redirect("citas:agenda_especialista")
    if request.user.is_staff:
        return redirect("/admin/")
    return redirect("citas:home")


@rol_requerido(Usuario.Rol.PACIENTE, accion="Agendamiento de cita en línea (RF-01)")
def agendar_cita(request):
    """Permite al paciente seleccionar especialista, fecha y turno libre sin traslapes."""
    disponibilidad_inicial = None
    especialista_sel = None
    fecha_sel = None

    if request.method == "POST":
        form = AgendarCitaForm(request.POST)
        if form.is_valid():
            especialista_sel = form.cleaned_data["especialista"]
            fecha_sel = form.cleaned_data["fecha"]
            hora_inicio = form.cleaned_data["hora_inicio"]
            motivo = form.cleaned_data["motivo_administrativo"]
            try:
                cita = agendar_cita_en_linea(
                    paciente=request.user,
                    especialista_id=especialista_sel.pk,
                    fecha=fecha_sel,
                    hora_inicio=hora_inicio,
                    motivo_administrativo=motivo,
                )
                messages.success(
                    request,
                    f"Cita confirmada con código {cita.codigo_reserva}. "
                    f"Estado: {cita.get_estado_display()}. "
                    f"Fecha: {cita.fecha:%d/%m/%Y} a las {cita.hora_inicio:%H:%M} "
                    f"con {cita.especialista.nombre_profesional}.",
                )
                return redirect("citas:mis_citas")
            except ValidationError as exc:
                for err in exc.messages:
                    form.add_error(None, err)
        else:
            esp_id = request.POST.get("especialista")
            fecha_str = request.POST.get("fecha")
            if esp_id and fecha_str:
                try:
                    # ARREGLO: se unifica el filtro con la rama GET para no
                    # mostrar disponibilidad de especialistas inactivos.
                    especialista_sel = Especialista.objects.select_related(
                        "usuario", "especialidad"
                    ).get(pk=esp_id, activo=True)
                    fecha_sel = date.fromisoformat(fecha_str)
                except (Especialista.DoesNotExist, ValueError):
                    pass
    else:
        initial = {}
        esp_id = request.GET.get("especialista")
        fecha_str = request.GET.get("fecha") or timezone.localdate().isoformat()
        if esp_id:
            try:
                especialista_sel = Especialista.objects.select_related(
                    "usuario", "especialidad"
                ).get(pk=esp_id, activo=True)
                initial["especialista"] = especialista_sel.pk
            except (Especialista.DoesNotExist, ValueError):
                pass
        try:
            fecha_sel = date.fromisoformat(fecha_str)
            # ARREGLO: se recorta la fecha recibida por GET al horizonte máximo
            # de 90 días para no calcular disponibilidad de fechas absurdas.
            fecha_maxima = timezone.localdate() + timedelta(days=90)
            if fecha_sel > fecha_maxima:
                fecha_sel = fecha_maxima
            initial["fecha"] = fecha_sel
        except ValueError:
            fecha_sel = timezone.localdate()
            initial["fecha"] = fecha_sel
        form = AgendarCitaForm(initial=initial)

    if especialista_sel and fecha_sel:
        disponibilidad_inicial = obtener_disponibilidad_especialista(
            especialista_sel, fecha_sel
        )

    return render(
        request,
        "citas/citas/agendar.html",
        {
            "form": form,
            "disponibilidad_inicial": disponibilidad_inicial,
        },
    )


@rol_requerido(Usuario.Rol.PACIENTE, accion="Consulta de citas del paciente")
def mis_citas(request):
    """Muestra al paciente únicamente sus propias citas registradas con estado Agendada."""
    citas = (
        Cita.objects.filter(paciente=request.user)
        .select_related("especialista__usuario", "especialista__especialidad")
        .order_by("fecha", "hora_inicio")
    )
    return render(request, "citas/citas/mis_citas.html", {"citas": citas})


@login_required
@require_GET
def api_disponibilidad(request):
    """
    Endpoint JSON para consultar disponibilidad real de turnos de un especialista en una fecha.
    No expone datos personales ni clínicos de ningún paciente.
    """
    esp_id = request.GET.get("especialista_id")
    fecha_str = request.GET.get("fecha")
    if not esp_id or not fecha_str:
        return JsonResponse(
            {"error": "Debe indicar especialista_id y fecha (YYYY-MM-DD)."},
            status=400,
        )

    try:
        especialista = Especialista.objects.select_related("usuario", "especialidad").get(
            pk=int(esp_id)
        )
        fecha = date.fromisoformat(fecha_str)
    except (ValueError, Especialista.DoesNotExist):
        return JsonResponse(
            {"error": "Especialista o formato de fecha inválido."},
            status=400,
        )

    # ARREGLO: se limita la consulta al horizonte máximo de agendamiento (90 días).
    horizonte_maximo = timezone.localdate() + timedelta(days=90)
    if fecha > horizonte_maximo:
        return JsonResponse(
            {
                "disponible": False,
                "mensaje": "Solo es posible consultar disponibilidad dentro de los próximos 90 días.",
                "turnos": [],
                "turnos_libres": [],
            }
        )

    resultado = obtener_disponibilidad_especialista(especialista, fecha)
    resultado["especialista"] = especialista.nombre_profesional
    resultado["especialidad"] = especialista.especialidad.nombre
    resultado["consultorio"] = especialista.consultorio
    resultado["duracion_minutos"] = especialista.duracion_cita_minutos
    return JsonResponse(resultado)


@rol_requerido(
    Usuario.Rol.RECEPCIONISTA,
    accion="Consulta de agenda operativa diaria de recepción (RF-01 / RNF-01)",
)
def agenda_recepcion(request):
    """
    Vista operativa diaria exclusiva para Recepcionista (RF-01 actualizado + RNF-01).
    Muestra la agenda diaria completa de los 6 especialistas con datos operativos
    (paciente, teléfono, médico y hora) sin acceso a información clínica.
    """
    fecha_param = request.GET.get("fecha", "").strip()
    mostrar_todas = request.GET.get("todas") == "1"
    especialista_param = request.GET.get("especialista", "").strip()

    especialistas_activos = list(
        Especialista.objects.filter(activo=True, especialidad__activa=True)
        .select_related("usuario", "especialidad")
        .prefetch_related("horarios")
        .order_by("especialidad__nombre", "usuario__last_name")
    )

    citas_qs = Cita.objects.select_related(
        "paciente",
        "especialista__usuario",
        "especialista__especialidad",
    ).order_by("fecha", "hora_inicio")

    fecha_filtro = None
    if not mostrar_todas:
        if fecha_param:
            try:
                fecha_filtro = date.fromisoformat(fecha_param)
            except ValueError:
                fecha_filtro = timezone.localdate()
        else:
            fecha_filtro = timezone.localdate()
        citas_qs = citas_qs.filter(fecha=fecha_filtro)

    especialista_filtro_id = None
    if especialista_param:
        try:
            especialista_filtro_id = int(especialista_param)
            citas_qs = citas_qs.filter(especialista_id=especialista_filtro_id)
        except ValueError:
            especialista_filtro_id = None

    fecha_resumen = fecha_filtro or timezone.localdate()
    citas_dia_todas = list(
        Cita.objects.filter(fecha=fecha_resumen, estado=Cita.Estado.AGENDADA)
        .values_list("especialista_id", flat=True)
    )
    vacaciones_dia = {
        v.especialista_id: v.motivo
        for v in VacacionEspecialista.objects.filter(
            fecha_inicio__lte=fecha_resumen,
            fecha_fin__gte=fecha_resumen,
        )
    }

    resumen_especialistas = []
    for esp in especialistas_activos:
        horarios_dia = [
            f"{h.hora_inicio:%H:%M} - {h.hora_fin:%H:%M}"
            for h in esp.horarios.all()
            if h.activo and h.dia_semana == fecha_resumen.weekday()
        ]
        motivo_vacacion = vacaciones_dia.get(esp.pk)
        if motivo_vacacion:
            jornada_texto = f"Bloqueado ({motivo_vacacion})"
            atiende_hoy = False
        elif horarios_dia:
            jornada_texto = ", ".join(horarios_dia)
            atiende_hoy = True
        else:
            jornada_texto = "Sin atención este día"
            atiende_hoy = False

        resumen_especialistas.append(
            {
                "especialista": esp,
                "atiende_hoy": atiende_hoy,
                "jornada_texto": jornada_texto,
                "total_citas": citas_dia_todas.count(esp.pk),
            }
        )

    return render(
        request,
        "citas/citas/agenda_recepcion.html",
        {
            "citas": citas_qs,
            "fecha_filtro": fecha_filtro,
            "fecha_resumen": fecha_resumen,
            "mostrar_todas": mostrar_todas,
            "especialistas_activos": especialistas_activos,
            "especialista_filtro_id": especialista_filtro_id,
            "resumen_especialistas": resumen_especialistas,
            "total_citas_dia": len(citas_dia_todas),
        },
    )


@rol_requerido(
    Usuario.Rol.ESPECIALISTA,
    accion="Consulta de agenda médica del especialista",
)
def agenda_especialista(request):
    """Agenda privada del especialista con acceso directo al historial clínico de sus pacientes."""
    especialista = get_object_or_404(
        Especialista.objects.select_related("usuario", "especialidad"),
        usuario=request.user,
    )
    citas = (
        Cita.objects.filter(especialista=especialista)
        .select_related("paciente")
        .order_by("fecha", "hora_inicio")
    )
    return render(
        request,
        "citas/clinico/agenda_especialista.html",
        {
            "especialista": especialista,
            "citas": citas,
        },
    )


@rol_requerido(
    Usuario.Rol.ESPECIALISTA,
    accion="Acceso al historial clínico completo del paciente (RNF-01)",
)
def historial_paciente(request, paciente_id: int):
    """
    Historial clínico completo y cifrado en reposo.
    Estrictamente restringido al rol Especialista; Recepcionista recibe HTTP 403.
    """
    especialista = get_object_or_404(Especialista, usuario=request.user)
    paciente = get_object_or_404(Usuario, pk=paciente_id, rol=Usuario.Rol.PACIENTE)
    ficha, _ = FichaClinica.objects.get_or_create(paciente=paciente)
    registros = ficha.registros.select_related(
        "especialista__usuario",
        "especialista__especialidad",
        "cita",
    ).all()
    citas_paciente = Cita.objects.filter(
        paciente=paciente, especialista=especialista
    ).order_by("-fecha", "-hora_inicio")

    ficha_form = FichaClinicaForm(instance=ficha)
    registro_form = RegistroClinicoForm()

    if request.method == "POST":
        tipo_accion = request.POST.get("accion")
        if tipo_accion == "actualizar_ficha":
            ficha_form = FichaClinicaForm(request.POST, instance=ficha)
            if ficha_form.is_valid():
                ficha_form.save()
                messages.success(
                    request,
                    "Ficha clínica actualizada y cifrada correctamente en la base de datos.",
                )
                return redirect("citas:historial_paciente", paciente_id=paciente.pk)
        elif tipo_accion == "nuevo_registro":
            registro_form = RegistroClinicoForm(request.POST)
            if registro_form.is_valid():
                nuevo = registro_form.save(commit=False)
                nuevo.ficha_clinica = ficha
                nuevo.especialista = especialista
                # ARREGLO: cita_id llega como string del POST; si no es numérico
                # SQLite lanza ValueError y provoca un error 500. Se convierte
                # de forma segura y se ignora si es inválido.
                cita_id_raw = request.POST.get("cita_id")
                try:
                    cita_id = int(cita_id_raw)
                except (TypeError, ValueError):
                    cita_id = None
                if cita_id:
                    nuevo.cita = citas_paciente.filter(pk=cita_id).first()
                nuevo.save()
                messages.success(
                    request,
                    "Evolución clínica registrada y cifrada de forma segura.",
                )
                return redirect("citas:historial_paciente", paciente_id=paciente.pk)

    auditorias_recientes = RegistroAuditoria.objects.filter(
        ruta__icontains=f"/clinico/paciente/{paciente.pk}/"
    )[:8]

    return render(
        request,
        "citas/clinico/historial_paciente.html",
        {
            "especialista": especialista,
            "paciente": paciente,
            "ficha": ficha,
            "registros": registros,
            "citas_paciente": citas_paciente,
            "ficha_form": ficha_form,
            "registro_form": registro_form,
            "auditorias_recientes": auditorias_recientes,
        },
    )


@rol_requerido(
    Usuario.Rol.ESPECIALISTA,
    accion="Consulta API de historial clínico completo (RNF-01)",
    es_api=True,
)
@require_GET
def api_historial_paciente(request, paciente_id: int):
    """
    Endpoint API protegido por RBAC para lectura del historial clínico cifrado.
    Bloquea automáticamente con HTTP 403 a Recepcionista, Paciente u otros roles.
    """
    paciente = get_object_or_404(Usuario, pk=paciente_id, rol=Usuario.Rol.PACIENTE)
    ficha, _ = FichaClinica.objects.get_or_create(paciente=paciente)
    registros = ficha.registros.select_related("especialista__usuario").all()
    return JsonResponse(
        {
            "paciente": {
                "id": paciente.pk,
                "nombre_completo": paciente.nombre_completo,
                "cedula": paciente.cedula,
            },
            "ficha_clinica": {
                "grupo_sanguineo": ficha.grupo_sanguineo,
                "alergias": ficha.alergias,
                "antecedentes_personales": ficha.antecedentes_personales,
                "antecedentes_familiares": ficha.antecedentes_familiares,
                "medicacion_habitual": ficha.medicacion_habitual,
            },
            "registros_clinicos": [
                {
                    "id": r.pk,
                    "fecha_atencion": r.fecha_atencion.isoformat(),
                    "especialista": r.especialista.nombre_profesional,
                    "sintomas": r.sintomas,
                    "diagnostico": r.diagnostico,
                    "plan_tratamiento": r.plan_tratamiento,
                }
                for r in registros
            ],
        }
    )
