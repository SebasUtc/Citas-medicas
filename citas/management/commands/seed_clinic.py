from datetime import date, time, timedelta
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from citas.models import (
    Cita,
    Especialidad,
    Especialista,
    FichaClinica,
    HorarioEspecialista,
    RegistroClinico,
    Usuario,
    VacacionEspecialista,
)


class Command(BaseCommand):
    help = "Inicializa el centro médico con los 6 especialistas, horarios, vacaciones, recepción y pacientes de prueba."

    @transaction.atomic
    def handle(self, *args, **options):
        clave_demo = "ClinicaEC2026!"
        hoy = timezone.localdate()

        # 1. Recepcionista
        recepcionista, creado = Usuario.objects.get_or_create(
            cedula="0910034065",
            defaults={
                "username": "0910034065",
                "first_name": "Elena",
                "last_name": "Morales Sánchez",
                "email": "recepcion@clinica.ec",
                "telefono": "0992345678",
                "fecha_nacimiento": date(1992, 5, 14),
                "rol": Usuario.Rol.RECEPCIONISTA,
                "acepta_lopdp": True,
                "fecha_consentimiento_lopdp": timezone.now(),
            },
        )
        if creado:
            recepcionista.set_password(clave_demo)
            recepcionista.save()

        # 2. Pacientes demo
        paciente_1, p1_creado = Usuario.objects.get_or_create(
            cedula="1710034065",
            defaults={
                "username": "1710034065",
                "first_name": "Juan Pablo",
                "last_name": "Torres Vega",
                "email": "juan.torres@correo.ec",
                "telefono": "0991112233",
                "fecha_nacimiento": date(1989, 8, 22),
                "rol": Usuario.Rol.PACIENTE,
                "acepta_lopdp": True,
                "fecha_consentimiento_lopdp": timezone.now(),
            },
        )
        if p1_creado:
            paciente_1.set_password(clave_demo)
            paciente_1.save()

        paciente_2, p2_creado = Usuario.objects.get_or_create(
            cedula="1104523699",
            defaults={
                "username": "1104523699",
                "first_name": "Lucía Fernanda",
                "last_name": "Herrera Loja",
                "email": "lucia.herrera@correo.ec",
                "telefono": "0987654321",
                "fecha_nacimiento": date(1995, 3, 10),
                "rol": Usuario.Rol.PACIENTE,
                "acepta_lopdp": True,
                "fecha_consentimiento_lopdp": timezone.now(),
            },
        )
        if p2_creado:
            paciente_2.set_password(clave_demo)
            paciente_2.save()

        # 3. Los 6 especialistas del caso de estudio
        datos_especialistas = [
            {
                "cedula": "1713175071",
                "first_name": "Valeria",
                "last_name": "Mendoza Ríos",
                "email": "vmendoza@clinica.ec",
                "telefono": "0993001101",
                "especialidad": "Medicina General",
                "descripcion": "Atención médica integral y medicina preventiva.",
                "consultorio": "Consultorio 101",
                "registro": "ACESS-MG-1042",
                "duracion": 30,
                "horarios": [
                    (0, time(8, 0), time(13, 0)),
                    (1, time(8, 0), time(13, 0)),
                    (2, time(8, 0), time(13, 0)),
                    (3, time(8, 0), time(13, 0)),
                    (4, time(8, 0), time(12, 0)),
                ],
                "vacacion_offset": (14, 16, "Congreso Nacional de Medicina"),
            },
            {
                "cedula": "0102658747",
                "first_name": "Carlos",
                "last_name": "Andrade Viteri",
                "email": "candrade@clinica.ec",
                "telefono": "0993001102",
                "especialidad": "Cardiología",
                "descripcion": "Evaluación cardiovascular, electrocardiografía y control hipertensivo.",
                "consultorio": "Consultorio 202",
                "registro": "ACESS-CA-2088",
                "duracion": 30,
                "horarios": [
                    (0, time(14, 0), time(18, 0)),
                    (2, time(14, 0), time(18, 0)),
                    (4, time(9, 0), time(13, 0)),
                    (5, time(9, 0), time(12, 0)),
                ],
                "vacacion_offset": (20, 22, "Vacaciones anuales"),
            },
            {
                "cedula": "1718452319",
                "first_name": "Sofía",
                "last_name": "Paredes Zambrano",
                "email": "sparedes@clinica.ec",
                "telefono": "0993001103",
                "especialidad": "Pediatría",
                "descripcion": "Control de niño sano, vacunación y atención pediátrica.",
                "consultorio": "Consultorio 104",
                "registro": "ACESS-PE-3115",
                "duracion": 30,
                "horarios": [
                    (0, time(8, 30), time(12, 30)),
                    (1, time(14, 0), time(18, 0)),
                    (3, time(8, 30), time(12, 30)),
                    (5, time(8, 30), time(12, 0)),
                ],
                "vacacion_offset": (25, 27, "Permiso académico"),
            },
            {
                "cedula": "0921548723",
                "first_name": "Andrés",
                "last_name": "Villacís Cedeño",
                "email": "avillacis@clinica.ec",
                "telefono": "0993001104",
                "especialidad": "Ginecología y Obstetricia",
                "descripcion": "Control prenatal, salud reproductiva y ginecología clínica.",
                "consultorio": "Consultorio 205",
                "registro": "ACESS-GO-4190",
                "duracion": 30,
                "horarios": [
                    (1, time(9, 0), time(13, 0)),
                    (2, time(9, 0), time(13, 0)),
                    (3, time(14, 0), time(18, 0)),
                    (4, time(14, 0), time(17, 30)),
                ],
                "vacacion_offset": None,
            },
            {
                "cedula": "1308452190",
                "first_name": "Gabriela",
                "last_name": "Cevallos Ortiz",
                "email": "gcevallos@clinica.ec",
                "telefono": "0993001105",
                "especialidad": "Dermatología",
                "descripcion": "Dermatología clínica, evaluación de lesiones y alergias cutáneas.",
                "consultorio": "Consultorio 301",
                "registro": "ACESS-DE-5221",
                "duracion": 30,
                "horarios": [
                    (0, time(9, 0), time(12, 30)),
                    (2, time(9, 0), time(12, 30)),
                    (4, time(9, 0), time(13, 0)),
                ],
                "vacacion_offset": None,
            },
            {
                "cedula": "1803451283",
                "first_name": "Mateo",
                "last_name": "Espinosa León",
                "email": "mespinosa@clinica.ec",
                "telefono": "0993001106",
                "especialidad": "Traumatología",
                "descripcion": "Lesiones deportivas, ortopedia y rehabilitación articular.",
                "consultorio": "Consultorio 304",
                "registro": "ACESS-TR-6077",
                "duracion": 30,
                "horarios": [
                    (1, time(15, 0), time(19, 0)),
                    (3, time(15, 0), time(19, 0)),
                    (5, time(9, 0), time(13, 0)),
                ],
                "vacacion_offset": None,
            },
        ]

        especialistas_creados = []
        for item in datos_especialistas:
            esp_obj, _ = Especialidad.objects.get_or_create(
                nombre=item["especialidad"],
                defaults={"descripcion": item["descripcion"]},
            )
            usr, u_creado = Usuario.objects.get_or_create(
                cedula=item["cedula"],
                defaults={
                    "username": item["cedula"],
                    "first_name": item["first_name"],
                    "last_name": item["last_name"],
                    "email": item["email"],
                    "telefono": item["telefono"],
                    "fecha_nacimiento": date(1982, 4, 15),
                    "rol": Usuario.Rol.ESPECIALISTA,
                    "acepta_lopdp": True,
                    "fecha_consentimiento_lopdp": timezone.now(),
                },
            )
            if u_creado:
                usr.set_password(clave_demo)
                usr.save()

            especialista, _ = Especialista.objects.get_or_create(
                usuario=usr,
                defaults={
                    "especialidad": esp_obj,
                    "registro_acess": item["registro"],
                    "consultorio": item["consultorio"],
                    "duracion_cita_minutos": item["duracion"],
                    "activo": True,
                },
            )
            especialistas_creados.append(especialista)

            for dia, h_ini, h_fin in item["horarios"]:
                HorarioEspecialista.objects.get_or_create(
                    especialista=especialista,
                    dia_semana=dia,
                    hora_inicio=h_ini,
                    defaults={"hora_fin": h_fin, "activo": True},
                )

            if item["vacacion_offset"] and not especialista.vacaciones.exists():
                ini_d, fin_d, motivo = item["vacacion_offset"]
                VacacionEspecialista.objects.create(
                    especialista=especialista,
                    fecha_inicio=hoy + timedelta(days=ini_d),
                    fecha_fin=hoy + timedelta(days=fin_d),
                    motivo=motivo,
                )

        # 4. Cita de ejemplo y ficha clínica cifrada (RF-01 + RNF-01)
        med_general = especialistas_creados[0]
        cardiologo = especialistas_creados[1]

        # Buscar el próximo día hábil que coincida con horario de Medicina General (Lun-Vie)
        fecha_ejemplo = hoy + timedelta(days=1)
        while fecha_ejemplo.weekday() not in {0, 1, 2, 3, 4}:
            fecha_ejemplo += timedelta(days=1)

        cita_ejemplo, _ = Cita.objects.get_or_create(
            especialista=med_general,
            fecha=fecha_ejemplo,
            hora_inicio=time(9, 0),
            estado=Cita.Estado.AGENDADA,
            defaults={
                "paciente": paciente_1,
                "hora_fin": time(9, 30),
                "motivo_administrativo": "Chequeo preventivo anual",
            },
        )

        # Cita para hoy (si hay jornada activa hoy) para visualizar la agenda operativa diaria
        horario_hoy = (
            HorarioEspecialista.objects.filter(
                dia_semana=hoy.weekday(),
                activo=True,
            )
            .select_related("especialista")
            .first()
        )
        if horario_hoy:
            inicio_dt = (
                timezone.datetime.combine(hoy, horario_hoy.hora_inicio)
                + timedelta(minutes=30)
            )
            fin_dt = inicio_dt + timedelta(minutes=horario_hoy.especialista.duracion_cita_minutos)
            if fin_dt.time() <= horario_hoy.hora_fin:
                Cita.objects.get_or_create(
                    especialista=horario_hoy.especialista,
                    fecha=hoy,
                    hora_inicio=inicio_dt.time(),
                    estado=Cita.Estado.AGENDADA,
                    defaults={
                        "paciente": paciente_2,
                        "hora_fin": fin_dt.time(),
                        "motivo_administrativo": "Control médico programado",
                    },
                )

        ficha_1, _ = FichaClinica.objects.get_or_create(
            paciente=paciente_1,
            defaults={
                "grupo_sanguineo": "O+",
                "alergias": "Alergia confirmada a penicilina.",
                "antecedentes_personales": "Hipertensión arterial leve controlada desde 2023.",
                "antecedentes_familiares": "Diabetes mellitus tipo 2 (rama materna).",
                "medicacion_habitual": "Losartán 50 mg cada 24 horas.",
            },
        )
        FichaClinica.objects.get_or_create(paciente=paciente_2)

        if not ficha_1.registros.exists():
            RegistroClinico.objects.create(
                ficha_clinica=ficha_1,
                especialista=cardiologo,
                cita=None,
                sintomas="Control periódico de presión arterial sin cefalea ni disnea.",
                diagnostico="I10 - Hipertensión esencial primaria compensada.",
                plan_tratamiento="Continuar Losartán 50 mg/día, dieta hiposódica y control en 3 meses.",
                notas_confidenciales="Paciente adherente al tratamiento. Dato protegido bajo RNF-01.",
            )

        self.stdout.write(
            self.style.SUCCESS(
                "Datos iniciales cargados correctamente: 6 especialistas, recepción, pacientes y registros clínicos cifrados."
            )
        )
