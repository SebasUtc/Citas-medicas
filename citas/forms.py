import re
from datetime import time, timedelta
from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import Cita, Especialista, FichaClinica, RegistroClinico, Usuario
from .validators import (
    normalizar_telefono_ecuador,
    validar_cedula_ecuador,
    validar_fecha_cita_no_pasada,
    validar_fecha_nacimiento,
    validar_nombre_persona,
    validar_telefono_ecuador,
)


class RegistroPacienteForm(UserCreationForm):
    """Formulario de registro en línea de pacientes bajo régimen de datos de Ecuador."""

    cedula = forms.CharField(
        label="Cédula de identidad (Ecuador)",
        max_length=10,
        help_text="Ingrese los 10 dígitos numéricos sin guiones (Ej. 1710034065).",
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Ej. 1710034065",
                "inputmode": "numeric",
                "pattern": r"\d{10}",
                "maxlength": "10",
                "autocomplete": "off",
            }
        ),
    )
    first_name = forms.CharField(
        label="Nombres",
        max_length=150,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Ej. María José",
                "autocomplete": "given-name",
            }
        ),
    )
    last_name = forms.CharField(
        label="Apellidos",
        max_length=150,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Ej. Zambrano Paredes",
                "autocomplete": "family-name",
            }
        ),
    )
    fecha_nacimiento = forms.DateField(
        label="Fecha de nacimiento",
        widget=forms.DateInput(
            attrs={
                "class": "form-control",
                "type": "date",
                "autocomplete": "bday",
            }
        ),
    )
    telefono = forms.CharField(
        label="Teléfono celular o convencional (Ecuador)",
        max_length=13,
        help_text="Celular: 09XXXXXXXX o +5939XXXXXXXX. Convencional: 02-07 + 7 dígitos.",
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Ej. 0991234567",
                "inputmode": "tel",
                "autocomplete": "tel",
            }
        ),
    )
    email = forms.EmailField(
        label="Correo electrónico",
        widget=forms.EmailInput(
            attrs={
                "class": "form-control",
                "placeholder": "nombre@correo.ec",
                "autocomplete": "email",
            }
        ),
    )
    acepta_lopdp = forms.BooleanField(
        label=(
            "Autorizo el tratamiento de mis datos personales y datos sensibles de salud "
            "conforme a la Ley Orgánica de Protección de Datos Personales (LOPDP) del Ecuador."
        ),
        required=True,
        error_messages={
            "required": "Debe aceptar el consentimiento informado de la LOPDP del Ecuador para registrarse."
        },
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )

    class Meta:
        model = Usuario
        fields = [
            "cedula",
            "first_name",
            "last_name",
            "fecha_nacimiento",
            "telefono",
            "email",
            "password1",
            "password2",
            "acepta_lopdp",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].label = "Contraseña"
        self.fields["password1"].widget.attrs.update(
            {"class": "form-control", "autocomplete": "new-password"}
        )
        self.fields["password2"].label = "Confirmar contraseña"
        self.fields["password2"].widget.attrs.update(
            {"class": "form-control", "autocomplete": "new-password"}
        )
        self.fields["fecha_nacimiento"].widget.attrs["max"] = timezone.localdate().isoformat()

    def clean_cedula(self):
        cedula = validar_cedula_ecuador(self.cleaned_data.get("cedula"))
        if Usuario.objects.filter(cedula=cedula).exists():
            raise ValidationError("Ya existe una cuenta registrada con esta cédula.")
        return cedula

    def clean_first_name(self):
        return validar_nombre_persona(self.cleaned_data.get("first_name"))

    def clean_last_name(self):
        return validar_nombre_persona(self.cleaned_data.get("last_name"))

    def clean_fecha_nacimiento(self):
        return validar_fecha_nacimiento(self.cleaned_data.get("fecha_nacimiento"))

    def clean_telefono(self):
        telefono = normalizar_telefono_ecuador(self.cleaned_data.get("telefono"))
        return validar_telefono_ecuador(telefono)

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if Usuario.objects.filter(email__iexact=email).exists():
            raise ValidationError("Este correo electrónico ya se encuentra registrado.")
        return email

    def save(self, commit=True):
        usuario = super().save(commit=False)
        usuario.username = self.cleaned_data["cedula"]
        usuario.rol = Usuario.Rol.PACIENTE
        usuario.acepta_lopdp = True
        usuario.fecha_consentimiento_lopdp = timezone.now()
        if commit:
            usuario.save()
            FichaClinica.objects.get_or_create(paciente=usuario)
        return usuario


class LoginIdentificadorForm(AuthenticationForm):
    """Formulario de inicio de sesión mediante cédula o correo electrónico."""

    username = forms.CharField(
        label="Cédula de identidad o correo electrónico",
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Ej. 1710034065 o usuario@clinica.ec",
                "autocomplete": "username",
                "autofocus": True,
            }
        ),
    )
    password = forms.CharField(
        label="Contraseña",
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control",
                "placeholder": "Ingrese su contraseña",
                "autocomplete": "current-password",
            }
        ),
    )


class AgendarCitaForm(forms.Form):
    """Formulario accesible para agendar cita médica en línea (RF-01)."""

    especialista = forms.ModelChoiceField(
        label="Especialista médico",
        queryset=Especialista.objects.filter(activo=True, especialidad__activa=True)
        .select_related("usuario", "especialidad")
        .order_by("especialidad__nombre", "usuario__last_name"),
        empty_label="-- Seleccione un especialista --",
        widget=forms.Select(attrs={"class": "form-select", "id": "id_especialista"}),
    )
    fecha = forms.DateField(
        label="Fecha de la cita",
        widget=forms.DateInput(
            attrs={
                "class": "form-control",
                "type": "date",
                "id": "id_fecha",
            }
        ),
    )
    hora_inicio = forms.CharField(
        label="Horario disponible",
        widget=forms.HiddenInput(attrs={"id": "id_hora_inicio"}),
        error_messages={"required": "Debe seleccionar un turno libre del calendario."},
    )
    motivo_administrativo = forms.CharField(
        label="Motivo breve de la consulta",
        min_length=5,
        max_length=255,
        help_text=(
            "Descripción general (ej. Control anual, primera consulta). "
            "Su historial clínico detallado es privado y solo lo gestiona su médico."
        ),
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Ej. Control general / Chequeo preventivo",
                "maxlength": "255",
            }
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # ARREGLO: además del mínimo (hoy), se limita el máximo del selector
        # de fecha al horizonte de 90 días de anticipación.
        self.fields["fecha"].widget.attrs["min"] = timezone.localdate().isoformat()
        self.fields["fecha"].widget.attrs["max"] = (
            timezone.localdate() + timedelta(days=90)
        ).isoformat()

    def clean_fecha(self):
        return validar_fecha_cita_no_pasada(self.cleaned_data.get("fecha"))

    def clean_hora_inicio(self):
        # MEJORA: se exige el formato estricto HH:MM (dos digitos por campo),
        # normalizando lo que antes aceptaba formatos sueltos como "9:3".
        raw = (self.cleaned_data.get("hora_inicio") or "").strip()
        if not re.fullmatch(r"\d{2}:\d{2}", raw):
            raise ValidationError("El formato de hora seleccionado no es válido (HH:MM).")
        try:
            return time(int(raw[:2]), int(raw[3:]))
        except (ValueError, TypeError) as exc:
            raise ValidationError("La hora seleccionada no es válida.") from exc


class FichaClinicaForm(forms.ModelForm):
    """Actualización de antecedentes cifrados de la ficha clínica (solo Especialista)."""

    class Meta:
        model = FichaClinica
        fields = [
            "grupo_sanguineo",
            "alergias",
            "antecedentes_personales",
            "antecedentes_familiares",
            "medicacion_habitual",
        ]
        widgets = {
            "grupo_sanguineo": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Ej. O+, A-, B+"}
            ),
            "alergias": forms.Textarea(
                attrs={"class": "form-control", "rows": 2, "placeholder": "Alergias a fármacos o alimentos"}
            ),
            "antecedentes_personales": forms.Textarea(
                attrs={"class": "form-control", "rows": 3}
            ),
            "antecedentes_familiares": forms.Textarea(
                attrs={"class": "form-control", "rows": 3}
            ),
            "medicacion_habitual": forms.Textarea(
                attrs={"class": "form-control", "rows": 2}
            ),
        }


class RegistroClinicoForm(forms.ModelForm):
    """Registro de evolución médica cifrada (exclusivo para Especialista)."""

    class Meta:
        model = RegistroClinico
        fields = ["sintomas", "diagnostico", "plan_tratamiento", "notas_confidenciales"]
        widgets = {
            "sintomas": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "diagnostico": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "plan_tratamiento": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "notas_confidenciales": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }
