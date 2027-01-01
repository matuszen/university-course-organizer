import json
from time import time

from django.conf import settings
from django.contrib.sessions.exceptions import SessionInterrupted
from django.contrib.sessions.middleware import SessionMiddleware
from django.db import DatabaseError, OperationalError, transaction
from django.http import JsonResponse
from django.utils.crypto import salted_hmac

from .models import LoginWindow, Semester


def health(request):
    try:
        Semester.objects.exists()
    except DatabaseError:
        return JsonResponse({"status": "niedostępny"}, status=503)
    return JsonResponse({"status": "ok"})


def attempts_remaining(request):
    address = request.META.get("REMOTE_ADDR", "")
    if settings.TRUST_PROXY:
        address = request.META.get("HTTP_X_REAL_IP") or address
    if request.content_type == "application/json":
        try:
            body = json.loads(request.body)
        except (ValueError, RecursionError):
            body = {}
    else:
        body = request.POST
    username = str(body.get("username", "")).strip()[:150] if isinstance(body, dict) else ""
    minute = int(time()) // 60
    with transaction.atomic():
        LoginWindow.objects.filter(minute__lt=minute).delete()
        for source, limit in [(address, 100), (address + "|" + username.casefold(), 10)]:
            key = salted_hmac("login", source, algorithm="sha256").hexdigest()
            window, _ = LoginWindow.objects.get_or_create(key=key, defaults={"minute": minute})
            if window.count >= limit:
                return False
            window.count += 1
            window.save(update_fields=["count"])
    return True


class WriteGuard:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            if settings.MAINTENANCE_FILE and settings.MAINTENANCE_FILE.exists():
                return JsonResponse({"detail": "Przerwa techniczna."}, status=503)
            if request.path_info in ("/login/", "/api/v1/auth/token/"):
                try:
                    if not attempts_remaining(request):
                        return JsonResponse(
                            {"detail": "Zbyt wiele prób. Spróbuj za minutę."},
                            status=429,
                            headers={"Retry-After": "60"},
                        )
                except DatabaseError:
                    return JsonResponse({"detail": "Baza jest niedostępna."}, status=503)
        return self.get_response(request)


def busy(exc):
    if "locked" not in str(exc).lower():
        raise exc
    return JsonResponse({"detail": "Baza jest zajęta. Spróbuj ponownie."}, status=503)


class SafeSessionMiddleware(SessionMiddleware):
    def process_exception(self, request, exception):
        if isinstance(exception, OperationalError):
            return busy(exception)

    def process_response(self, request, response):
        try:
            return super().process_response(request, response)
        except (OperationalError, SessionInterrupted) as exc:
            if isinstance(exc, SessionInterrupted):
                return JsonResponse({"detail": "Sesja wygasła."}, status=503)
            return busy(exc)
