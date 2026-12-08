import re
from datetime import date, timedelta
from django.core.exceptions import ValidationError
from django.utils import timezone


PROVINCIAS_ECUADOR_VALIDAS = set(range(1, 25)) | {30}

REGEX_NOMBRE_EC = re.compile(r"^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+(?:[ '\-][A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)*$")
REGEX_CELULAR_EC = re.compile(r"^(?:09\d{8}|\+5939\d{8})$")
REGEX_CONVENCIONAL_EC = re.compile(r"^(?:0[2-7]\d{7}|\+593[2-7]\d{7})$")


def calcular_digito_verificador_cedula(primeros_nueve: str) -> int:
    """Calcula el décimo dígito verificador (Módulo 10) de la cédula ecuatoriana."""
    coeficientes = [2, 1, 2, 1, 2, 1, 2, 1, 2]
    suma = 0
    for idx, coef in enumerate(coeficientes):
        producto = int(primeros_nueve[idx]) * coef
        if producto >= 10:
            producto -= 9
        suma += producto
    residuo = suma % 10
    return 0 if residuo == 0 else 10 - residuo


def validar_cedula_ecuador(valor: str) -> str:
    """
    Valida una Cédula de Identidad ecuatoriana según el Registro Civil del Ecuador:
    - Exactamente 10 dígitos numéricos.
    - Código de provincia entre 01 y 24, o 30 (ecuatorianos en el exterior).
    - Tercer dígito menor a 6 (persona natural).
    - Décimo dígito verificador válido mediante algoritmo Módulo 10.
    """
    if valor is None:
        raise ValidationError("La cédula de identidad es obligatoria.")

    cedula = str(valor).strip()
    if not re.fullmatch(r"\d{10}", cedula):
        raise ValidationError(
            "La cédula ecuatoriana debe contener exactamente 10 dígitos numéricos."
        )

    if len(set(cedula)) == 1:
        raise ValidationError("La cédula ingresada no es válida.")

    provincia = int(cedula[:2])
    if provincia not in PROVINCIAS_ECUADOR_VALIDAS:
        raise ValidationError(
            "El código de provincia (dos primeros dígitos) debe estar entre 01 y 24, o 30."
        )

    tercer_digito = int(cedula[2])
    if tercer_digito >= 6:
        raise ValidationError(
            "El tercer dígito de una cédula de persona natural debe ser menor a 6."
        )

    digito_esperado = calcular_digito_verificador_cedula(cedula[:9])
    if int(cedula[9]) != digito_esperado:
        raise ValidationError(
            "El dígito verificador de la cédula ecuatoriana no es válido."
        )

    return cedula


def normalizar_telefono_ecuador(valor: str) -> str:
    """Elimina espacios y guiones de un número telefónico ecuatoriano."""
    if valor is None:
        return ""
    return re.sub(r"[\s\-()]+", "", str(valor).strip())


def validar_telefono_ecuador(valor: str) -> str:
    """
    Valida teléfonos de Ecuador:
    - Celular: 09XXXXXXXX (10 dígitos) o +5939XXXXXXXX.
    - Convencional: 0[2-7]XXXXXXX (9 dígitos) o +593[2-7]XXXXXXX.
    """
    telefono = normalizar_telefono_ecuador(valor)
    if not telefono:
        raise ValidationError("El número de teléfono es obligatorio.")

    if REGEX_CELULAR_EC.match(telefono) or REGEX_CONVENCIONAL_EC.match(telefono):
        return telefono

    raise ValidationError(
        "Ingrese un teléfono ecuatoriano válido: celular (09XXXXXXXX o +5939XXXXXXXX) "
        "o convencional (02-07 seguido de 7 dígitos)."
    )


def validar_nombre_persona(valor: str) -> str:
    """Valida nombres y apellidos sin números ni caracteres inválidos."""
    if valor is None:
        raise ValidationError("Este campo es obligatorio.")
    texto = " ".join(str(valor).strip().split())
    if len(texto) < 2:
        raise ValidationError("Debe ingresar al menos 2 caracteres.")
    if not REGEX_NOMBRE_EC.match(texto):
        raise ValidationError(
            "Solo se permiten letras (incluyendo tildes y ñ), espacios, guiones o apóstrofes."
        )
    return texto


def validar_fecha_nacimiento(fecha: date) -> date:
    """Valida que la fecha de nacimiento sea coherente y no futura."""
    if fecha is None:
        raise ValidationError("La fecha de nacimiento es obligatoria.")
    hoy = timezone.localdate()
    if fecha > hoy:
        raise ValidationError("La fecha de nacimiento no puede ser una fecha futura.")
    edad = hoy.year - fecha.year - ((hoy.month, hoy.day) < (fecha.month, fecha.day))
    if edad > 120:
        raise ValidationError("La fecha de nacimiento excede el rango máximo permitido (120 años).")
    return fecha


def validar_fecha_cita_no_pasada(fecha: date) -> date:
    """
    Valida que la fecha solicitada para una cita:
    - No sea anterior al día actual.
    - No exceda el horizonte máximo de agendamiento (90 días).
    ARREGLO: antes solo se bloqueaban fechas pasadas, permitiendo agendar
    en fechas absurdamente lejanas (ej. año 9999).
    """
    if fecha is None:
        raise ValidationError("La fecha de la cita es obligatoria.")
    hoy = timezone.localdate()
    if fecha < hoy:
        raise ValidationError("No es posible agendar citas en fechas pasadas.")
    # ARREGLO: horizonte máximo de agendamiento a 90 días de anticipación.
    horizonte_maximo = hoy + timedelta(days=90)
    if fecha > horizonte_maximo:
        raise ValidationError(
            "Solo es posible agendar citas con un máximo de 90 días de anticipación."
        )
    return fecha
