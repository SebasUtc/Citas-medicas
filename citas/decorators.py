from functools import wraps
from django.contrib.auth.views import redirect_to_login
from django.http import JsonResponse
from django.shortcuts import render

from .models import RegistroAuditoria


def _registrar_auditoria(request, accion: str, permitido: bool, codigo_http: int, detalle: str = ""):
    usuario = request.user if getattr(request, "user", None) and request.user.is_authenticated else None
    rol = getattr(usuario, "rol", "") if usuario else "ANONIMO"
    RegistroAuditoria.objects.create(
        usuario=usuario,
        rol_usuario=rol,
        ruta=request.path[:255],
        accion=accion[:120],
        permitido=permitido,
        codigo_http=codigo_http,
        detalle=detalle[:255],
    )


def rol_requerido(*roles_permitidos, accion: str = "Acceso a recurso protegido", es_api: bool = False):
    """
    Decorador RBAC estricto (RNF-01).
    Bloquea con HTTP 403 a cualquier usuario autenticado cuyo rol no esté autorizado
    y registra el intento en RegistroAuditoria.
    """

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                _registrar_auditoria(
                    request,
                    accion=accion,
                    permitido=False,
                    codigo_http=401 if es_api else 302,
                    detalle="Usuario no autenticado.",
                )
                if es_api:
                    return JsonResponse(
                        {
                            "error": "No autenticado",
                            "detalle": "Debe iniciar sesión para acceder a este recurso.",
                        },
                        status=401,
                    )
                return redirect_to_login(request.get_full_path())

            if request.user.rol not in roles_permitidos:
                detalle = (
                    f"Acceso denegado por RBAC: el rol '{request.user.get_rol_display()}' "
                    f"no tiene autorización para '{accion}'."
                )
                _registrar_auditoria(
                    request,
                    accion=accion,
                    permitido=False,
                    codigo_http=403,
                    detalle=detalle,
                )
                if es_api:
                    return JsonResponse(
                        {
                            "error": "Acceso denegado (HTTP 403)",
                            "detalle": detalle,
                        },
                        status=403,
                    )
                return render(
                    request,
                    "citas/errors/403.html",
                    {
                        "mensaje_error": detalle,
                        "recurso": accion,
                    },
                    status=403,
                )

            _registrar_auditoria(
                request,
                accion=accion,
                permitido=True,
                codigo_http=200,
                detalle="Acceso autorizado por RBAC.",
            )
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator
