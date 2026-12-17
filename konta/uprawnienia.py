from functools import wraps

from django.core.exceptions import PermissionDenied


def wymaga_roli(*role):
    """Dekorator widoku: wpuszcza tylko podane role (administrator zawsze ma dostęp)."""

    def dekorator(widok):
        @wraps(widok)
        def opakowany(request, *args, **kwargs):
            if not request.user.is_authenticated or not request.user.ma_role(*role):
                raise PermissionDenied
            return widok(request, *args, **kwargs)

        return opakowany

    return dekorator
