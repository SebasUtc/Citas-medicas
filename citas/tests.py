from datetime import date, time, timedelta
from django.core.exceptions import ValidationError
from django.db import connection
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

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
from .services import agendar_cita_en_linea, obtener_disponibilidad_especialista
from .validators import (
    validar_cedula_ecuador,
    validar_fecha_nacimiento,
    validar_nombre_persona,
    validar_telefono_ecuador,
)


class ValidadoresEcuadorTests(TestCase):
    """Pruebas unitarias para validaciones bajo el régimen de datos de Ecuador."""

    def test_cedula_ecuador_valida(self):
        self.assertEqual(validar_cedula_ecuador("1710034065"), "1710034065")
        self.assertEqual(validar_cedula_ecuador("0102658747"), "0102658747")
        # Provincia 30 (ecuatorianos en el exterior) con verificador válido
        self.assertEqual(validar_cedula_ecuador("3000000004"), "3000000004")

    def test_cedulas_ecuador_invalidas(self):
        invalidas = [
            "",
            "123456789",       # menos de 10 dígitos
            "17100340651",     # más de 10 dígitos
            "171003406A",      # caracteres no numéricos
            "2222222222",      # todos dígitos iguales
            "2510034065",      # provincia inexistente
            "0010034065",      # provincia 00 inválida
            "1760034060",      # tercer dígito >= 6
            "1710034069",      # dígito verificador incorrecto
        ]
        for ced in invalidas:
            with self.assertRaises(ValidationError, msg=f"Debió fallar cédula: {ced}"):
                validar_cedula_ecuador(ced)

    def test_telefonos_ecuador(self):
        self.assertEqual(validar_telefono_ecuador("0991234567"), "0991234567")
        self.assertEqual(validar_telefono_ecuador("+593991234567"), "+593991234567")
        self.assertEqual(validar_telefono_ecuador("022345678"), "022345678")
        self.assertEqual(validar_telefono_ecuador("+59342345678"), "+59342345678")

        for invalido in ["0891234567", "09912345", "1234567890", "012345678"]:
            with self.assertRaises(ValidationError):
                validar_telefono_ecuador(invalido)

    def test_nombres_y_fecha_nacimiento(self):
        self.assertEqual(validar_nombre_persona("María José"), "María José")
        with self.assertRaises(ValidationError):
            validar_nombre_persona("Juan123")
        with self.assertRaises(ValidationError):
            validar_fecha_nacimiento(timezone.localdate() + timedelta(days=1))
        with self.assertRaises(ValidationError):
            validar_fecha_nacimiento(date(1850, 1, 1))


class BaseClinicaTestCase(TestCase):
    """Fixture base con especialistas, horarios, vacaciones, pacientes y recepción."""

    def setUp(self):
        self.clave = "PruebaSegura2026!"
        self.hoy = timezone.localdate()

        self.especialidad = Especialidad.objects.create(nombre="Cardiología")
        self.usr_esp = Usuario.objects.create_user(
            username="0102658747",
            cedula="0102658747",
            first_name="Carlos",
            last_name="Andrade",
            email="candrade@clinica.ec",
            telefono="0993001102",
            rol=Usuario.Rol.ESPECIALISTA,
            acepta_lopdp=True,
            password=self.clave,
        )
        self.especialista = Especialista.objects.create(
            usuario=self.usr_esp,
            especialidad=self.especialidad,
            consultorio="Consultorio 202",
            duracion_cita_minutos=30,
        )

        # Próximo día disponible (mañana) con horario 09:00 a 11:00
        self.fecha_habil = self.hoy + timedelta(days=1)
        HorarioEspecialista.objects.create(
            especialista=self.especialista,
            dia_semana=self.fecha_habil.weekday(),
            hora_inicio=time(9, 0),
            hora_fin=time(11, 0),
        )

        # Vacación dentro de 10 días
        self.fecha_vacacion = self.hoy + timedelta(days=10)
        VacacionEspecialista.objects.create(
            especialista=self.especialista,
            fecha_inicio=self.fecha_vacacion,
            fecha_fin=self.fecha_vacacion + timedelta(days=1),
            motivo="Vacaciones programadas",
        )

        self.paciente_1 = Usuario.objects.create_user(
            username="1710034065",
            cedula="1710034065",
            first_name="Juan Pablo",
            last_name="Torres",
            email="juan@correo.ec",
            telefono="0991112233",
            fecha_nacimiento=date(1990, 5, 10),
            rol=Usuario.Rol.PACIENTE,
            acepta_lopdp=True,
            password=self.clave,
        )
        self.paciente_2 = Usuario.objects.create_user(
            username="1104523699",
            cedula="1104523699",
            first_name="Lucía",
            last_name="Herrera",
            email="lucia@correo.ec",
            telefono="0987654321",
            fecha_nacimiento=date(1994, 7, 20),
            rol=Usuario.Rol.PACIENTE,
            acepta_lopdp=True,
            password=self.clave,
        )
        self.recepcionista = Usuario.objects.create_user(
            username="0910034065",
            cedula="0910034065",
            first_name="Elena",
            last_name="Morales",
            email="recepcion@clinica.ec",
            telefono="0992345678",
            rol=Usuario.Rol.RECEPCIONISTA,
            acepta_lopdp=True,
            password=self.clave,
        )

        self.ficha = FichaClinica.objects.create(
            paciente=self.paciente_1,
            grupo_sanguineo="O+",
            alergias="Alergia severa a penicilina",
            antecedentes_personales="Hipertensión arterial controlada",
        )
        self.registro = RegistroClinico.objects.create(
            ficha_clinica=self.ficha,
            especialista=self.especialista,
            sintomas="Palpitaciones leves ocasionales",
            diagnostico="I10 Hipertensión esencial",
            plan_tratamiento="Losartán 50 mg cada 24h",
        )


class RF01AgendamientoTests(BaseClinicaTestCase):
    """Pruebas funcionales y de aceptación del RF-01."""

    def test_disponibilidad_real_y_bloqueo_vacaciones(self):
        disp_habil = obtener_disponibilidad_especialista(self.especialista, self.fecha_habil)
        self.assertTrue(disp_habil["disponible"])
        self.assertEqual(disp_habil["turnos_libres"], ["09:00", "09:30", "10:00", "10:30"])

        disp_vac = obtener_disponibilidad_especialista(self.especialista, self.fecha_vacacion)
        self.assertFalse(disp_vac["disponible"])
        self.assertIn("Vacaciones", disp_vac["mensaje"])

    def test_agendar_cita_registra_agendada_y_bloquea_traslape(self):
        self.client.login(username="1710034065", password=self.clave)
        resp = self.client.post(
            reverse("citas:agendar_cita"),
            {
                "especialista": self.especialista.pk,
                "fecha": self.fecha_habil.isoformat(),
                "hora_inicio": "09:30",
                "motivo_administrativo": "Control preventivo cardiovascular",
            },
        )
        self.assertRedirects(resp, reverse("citas:mis_citas"))

        cita = Cita.objects.get(especialista=self.especialista, fecha=self.fecha_habil, hora_inicio=time(9, 30))
        self.assertEqual(cita.estado, Cita.Estado.AGENDADA)
        self.assertEqual(cita.get_estado_display(), "Agendada")

        # Verificar que el horario quedó bloqueado de inmediato en la disponibilidad real
        disp_actual = obtener_disponibilidad_especialista(self.especialista, self.fecha_habil)
        self.assertNotIn("09:30", disp_actual["turnos_libres"])

        # Segundo usuario intenta reservar el mismo turno -> rechazado sin traslape
        with self.assertRaises(ValidationError):
            agendar_cita_en_linea(
                paciente=self.paciente_2,
                especialista_id=self.especialista.pk,
                fecha=self.fecha_habil,
                hora_inicio=time(9, 30),
                motivo_administrativo="Intento simultáneo",
            )
        self.assertEqual(
            Cita.objects.filter(
                especialista=self.especialista,
                fecha=self.fecha_habil,
                hora_inicio=time(9, 30),
            ).count(),
            1,
        )

    def test_registro_paciente_y_login_por_cedula_o_correo(self):
        resp = self.client.post(
            reverse("citas:registro"),
            {
                "cedula": "1718452319",
                "first_name": "Mateo",
                "last_name": "Cárdenas",
                "fecha_nacimiento": "1998-04-12",
                "telefono": "0998887766",
                "email": "mateo.cardenas@correo.ec",
                "password1": "ClaveSeguraEC2026!",
                "password2": "ClaveSeguraEC2026!",
                "acepta_lopdp": "on",
            },
        )
        self.assertRedirects(resp, reverse("citas:agendar_cita"))
        nuevo = Usuario.objects.get(cedula="1718452319")
        self.assertEqual(nuevo.rol, Usuario.Rol.PACIENTE)
        self.assertTrue(nuevo.acepta_lopdp)
        self.assertTrue(FichaClinica.objects.filter(paciente=nuevo).exists())

        self.client.logout()
        login_ok = self.client.login(username="mateo.cardenas@correo.ec", password="ClaveSeguraEC2026!")
        self.assertTrue(login_ok)

    def test_rf01_actualizado_agenda_operativa_recepcion_sin_historial(self):
        # 1. Paciente agenda un turno libre y el horario queda bloqueado al instante
        self.client.login(username="1710034065", password=self.clave)
        resp_agenda = self.client.post(
            reverse("citas:agendar_cita"),
            {
                "especialista": self.especialista.pk,
                "fecha": self.fecha_habil.isoformat(),
                "hora_inicio": "10:30",
                "motivo_administrativo": "Control preventivo",
            },
        )
        self.assertRedirects(resp_agenda, reverse("citas:mis_citas"))
        disp = obtener_disponibilidad_especialista(self.especialista, self.fecha_habil)
        self.assertNotIn("10:30", disp["turnos_libres"])
        self.client.logout()

        # 2. Recepcionista visualiza la cita en la agenda operativa diaria con datos operativos
        self.client.login(username="0910034065", password=self.clave)
        resp_rec = self.client.get(
            reverse("citas:agenda_recepcion"),
            {
                "fecha": self.fecha_habil.isoformat(),
                "especialista": str(self.especialista.pk),
            },
        )
        self.assertEqual(resp_rec.status_code, 200)
        html_rec = resp_rec.content.decode("utf-8")
        # Datos operativos obligatorios: paciente, teléfono, médico y hora
        self.assertIn("Juan Pablo Torres", html_rec)
        self.assertIn("0991112233", html_rec)
        self.assertIn("Carlos Andrade", html_rec)
        self.assertIn("10:30", html_rec)
        # Resumen operativo diario de especialistas presente y cero información clínica
        self.assertIn("Resumen Operativo del", html_rec)
        self.assertNotIn("Alergia severa a penicilina", html_rec)
        self.assertNotIn("I10 Hipertensión esencial", html_rec)
        # Recepcionista bloqueada en historial clínico (HTTP 403)
        resp_403 = self.client.get(
            reverse("citas:historial_paciente", args=[self.paciente_1.pk])
        )
        self.assertEqual(resp_403.status_code, 403)
        self.client.logout()

        # 3. Solo el especialista consulta el historial médico completo
        self.client.login(username="0102658747", password=self.clave)
        resp_esp = self.client.get(
            reverse("citas:historial_paciente", args=[self.paciente_1.pk])
        )
        self.assertEqual(resp_esp.status_code, 200)
        self.assertIn("Alergia severa a penicilina", resp_esp.content.decode("utf-8"))


class RNF01ConfidencialidadRBACCifradoTests(BaseClinicaTestCase):
    """Pruebas de aceptación del RNF-01 (RBAC, HTTP 403 para Recepcionista y cifrado en BD)."""

    def test_recepcionista_bloqueada_100_por_ciento_con_http_403(self):
        self.client.login(username="0910034065", password=self.clave)

        rutas_clinicas = [
            ("GET", reverse("citas:agenda_especialista")),
            ("GET", reverse("citas:historial_paciente", args=[self.paciente_1.pk])),
            ("POST", reverse("citas:historial_paciente", args=[self.paciente_1.pk])),
            ("GET", reverse("citas:historial_paciente", args=[99999])),
            ("GET", reverse("citas:api_historial_paciente", args=[self.paciente_1.pk])),
        ]

        for metodo, url in rutas_clinicas:
            resp = self.client.get(url) if metodo == "GET" else self.client.post(url, {"accion": "actualizar_ficha"})
            self.assertEqual(
                resp.status_code,
                403,
                msg=f"La ruta {metodo} {url} debía retornar HTTP 403 para Recepcionista.",
            )

        self.assertEqual(
            RegistroAuditoria.objects.filter(
                usuario=self.recepcionista,
                permitido=False,
                codigo_http=403,
            ).count(),
            len(rutas_clinicas),
        )

    def test_recepcionista_solo_ve_datos_administrativos(self):
        agendar_cita_en_linea(
            paciente=self.paciente_1,
            especialista_id=self.especialista.pk,
            fecha=self.fecha_habil,
            hora_inicio=time(10, 0),
            motivo_administrativo="Control administrativo",
        )
        self.client.login(username="0910034065", password=self.clave)
        resp = self.client.get(
            reverse("citas:agenda_recepcion"),
            {"fecha": self.fecha_habil.isoformat()},
        )
        self.assertEqual(resp.status_code, 200)
        contenido = resp.content.decode("utf-8")
        # Datos administrativos visibles
        self.assertIn("1710034065", contenido)
        self.assertIn("Juan Pablo Torres", contenido)
        self.assertIn("Agendada", contenido)
        # Cero datos clínicos confidenciales expuestos
        self.assertNotIn("penicilina", contenido)
        self.assertNotIn("Losartán", contenido)
        self.assertNotIn("Palpitaciones", contenido)

    def test_especialista_accede_al_historial_clinico_completo(self):
        self.client.login(username="0102658747", password=self.clave)
        resp = self.client.get(
            reverse("citas:historial_paciente", args=[self.paciente_1.pk])
        )
        self.assertEqual(resp.status_code, 200)
        contenido = resp.content.decode("utf-8")
        self.assertIn("Alergia severa a penicilina", contenido)
        self.assertIn("I10 Hipertensión esencial", contenido)

        resp_api = self.client.get(
            reverse("citas:api_historial_paciente", args=[self.paciente_1.pk])
        )
        self.assertEqual(resp_api.status_code, 200)
        data = resp_api.json()
        self.assertEqual(data["ficha_clinica"]["alergias"], "Alergia severa a penicilina")

    def test_datos_clinicos_cifrados_en_base_de_datos(self):
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT alergias, antecedentes_personales FROM citas_fichaclinica WHERE id = %s",
                [self.ficha.pk],
            )
            alergias_raw, antecedentes_raw = cursor.fetchone()

            cursor.execute(
                "SELECT sintomas, diagnostico, plan_tratamiento FROM citas_registroclinico WHERE id = %s",
                [self.registro.pk],
            )
            sintomas_raw, diag_raw, plan_raw = cursor.fetchone()

        self.assertTrue(alergias_raw.startswith("ENC$v1$"))
        self.assertTrue(antecedentes_raw.startswith("ENC$v1$"))
        self.assertTrue(sintomas_raw.startswith("ENC$v1$"))
        self.assertTrue(diag_raw.startswith("ENC$v1$"))
        self.assertTrue(plan_raw.startswith("ENC$v1$"))

        self.assertNotIn("penicilina", alergias_raw)
        self.assertNotIn("Hipertensión", diag_raw)
        self.assertNotIn("Losartán", plan_raw)
