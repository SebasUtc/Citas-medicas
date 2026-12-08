from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q

Usuario = get_user_model()


class IdentificadorBackend(ModelBackend):
    """Permite autenticar por cédula ecuatoriana, correo electrónico o nombre de usuario."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        identificador = (username or kwargs.get("identificador") or "").strip()
        if not identificador or not password:
            return None

        try:
            user = Usuario.objects.get(
                Q(cedula=identificador)
                | Q(email__iexact=identificador)
                | Q(username__iexact=identificador)
            )
        except Usuario.DoesNotExist:
            return None
        except Usuario.MultipleObjectsReturned:
            return None

        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
