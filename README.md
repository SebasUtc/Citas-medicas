# Centro Médico Integral — Sistema de Citas Médicas (Iteración 1: RF-01 y RNF-01)

Sistema web desarrollado en **Django** con entorno virtual (`venv`), base de datos integrada **SQLite** (`db.sqlite3`), validaciones bajo el régimen de identificación y protección de datos del **Ecuador** (cédula de 10 dígitos Módulo 10, teléfonos ecuatorianos, LOPDP), control de acceso basado en roles (**RBAC**) y cifrado en reposo (**Fernet**).

## Alcance de esta Iteración


- **RF-01 (Actualizado con el reto) — Agendamiento en línea sin traslapes y agenda operativa diaria:**
  - Registro e inicio de sesión de pacientes (por cédula ecuatoriana o correo electrónico).
  - Cálculo de disponibilidad real para los **6 especialistas** del centro médico según horarios semanales, vacaciones/bloqueos y hora actual (`America/Guayaquil`).
  - Horizonte de agendamiento limitado a un máximo de **90 días de anticipación** (validado en formulario, modelo y API de disponibilidad).
  - Confirmación atómica (`transaction.atomic` + `select_for_update` + `UniqueConstraint` en SQLite) que registra la cita con estado **`Agendada`** y bloquea el turno de inmediato para otros usuarios.
  - Agenda operativa diaria completa para **Recepción** (`/recepcion/agenda/`) con resumen de los 6 especialistas y datos operativos de cada cita (paciente, teléfono, médico y hora), sin acceso al historial clínico confidencial (restringido exclusivamente al médico especialista).
- **RNF-01 — Confidencialidad de datos de salud (RBAC + Cifrado):**
  - El historial clínico (`FichaClinica` y `RegistroClinico`) se cifra en reposo mediante `cryptography.fernet.Fernet` (`ENC$v1$...`).
  - Solo el rol **Especialista** puede acceder y editar el historial clínico completo.
  - El rol **Recepcionista** queda limitado exclusivamente a la agenda administrativa (`/recepcion/agenda/`).
  - El **100%** de los intentos de acceso al historial clínico desde el rol **Recepcionista** (o roles no autorizados) se bloquean automáticamente con **HTTP 403** y se registran en `RegistroAuditoria`.

## Cómo ejecutar el proyecto


```bash
python3 -m venv venv
source venv/bin/activate
python manage.py migrate
python manage.py seed_clinic
python manage.py test -v 2
python manage.py runserver
```

## Cuentas de demostración (cargadas por `seed_clinic`)

Contraseña común: `ClinicaEC2026!`

| Rol | Nombre | Cédula | Correo |
| --- | --- | --- | --- |
| Paciente | Juan Pablo Torres Vega | `1710034065` | `juan.torres@correo.ec` |
| Paciente | Lucía Fernanda Herrera Loja | `1104523699` | `lucia.herrera@correo.ec` |
| Recepcionista | Elena Morales Sánchez | `0910034065` | `recepcion@clinica.ec` |
| Especialista (Medicina General) | Dra. Valeria Mendoza Ríos | `1713175071` | `vmendoza@clinica.ec` |
| Especialista (Cardiología) | Dr. Carlos Andrade Viteri | `0102658747` | `candrade@clinica.ec` |
- Revisión de entorno y pruebas lista.
anotar revision de rutas principales
Control de turnos ocupados revisado sin errores.
Permisos por rol comprobados en pruebas locales.
Datos iniciales de prueba verificados en el entorno.
Checklist previo a la exposición completado.
- Correcciones de seguridad: manejo seguro de `cita_id` en registro clínico (evita error 500 con entradas inválidas), horizonte máximo de agendamiento de 90 días, formato estricto `HH:MM` para la hora de la cita y depuración de código muerto en servicios.
- Limpieza de repositorio: se retiran de versionamiento la base de datos local, caches `__pycache__`, `.DS_Store` y variables de entorno (`.env`).
