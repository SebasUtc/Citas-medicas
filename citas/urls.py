from django.urls import path

from . import views

app_name = "citas"

urlpatterns = [
    path("", views.home, name="home"),
    # Autenticación y registro de pacientes (Ecuador + LOPDP)
    path("cuenta/registro/", views.registro_paciente, name="registro"),
    path("cuenta/ingresar/", views.LoginClinicaView.as_view(), name="login"),
    path("cuenta/salir/", views.LogoutClinicaView.as_view(), name="logout"),
    path("cuenta/redirigir/", views.redireccion_rol, name="redireccion_rol"),
    # RF-01: Agendamiento en línea de citas médicas
    path("citas/agendar/", views.agendar_cita, name="agendar_cita"),
    path("citas/mis-citas/", views.mis_citas, name="mis_citas"),
    path("api/disponibilidad/", views.api_disponibilidad, name="api_disponibilidad"),
    # RNF-01: Recepción (solo datos administrativos)
    path("recepcion/agenda/", views.agenda_recepcion, name="agenda_recepcion"),
    # RNF-01: Especialista (historial clínico cifrado - HTTP 403 para Recepcionista)
    path("clinico/agenda/", views.agenda_especialista, name="agenda_especialista"),
    path(
        "clinico/paciente/<int:paciente_id>/historial/",
        views.historial_paciente,
        name="historial_paciente",
    ),
    path(
        "api/clinico/paciente/<int:paciente_id>/historial/",
        views.api_historial_paciente,
        name="api_historial_paciente",
    ),
]
