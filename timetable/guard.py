from time import time

from django.conf import settings
from django.db import DatabaseError, transaction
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
    key = salted_hmac("login", address, algorithm="sha256").hexdigest()
    minute = int(time()) // 60
    with transaction.atomic():
        LoginWindow.objects.filter(minute__lt=minute).delete()
        window, _ = LoginWindow.objects.get_or_create(key=key, defaults={"minute": minute})
        if window.count >= 10:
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
