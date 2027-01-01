from datetime import timedelta

from django.contrib.auth.models import User
from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.db.models import F
from django.db.models.signals import pre_save
from django.dispatch import receiver
from django.http import JsonResponse
from django.utils import timezone
from rest_framework.authentication import TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import AuthenticationFailed

from .models import AccountState, Activity, ApiKey

ACCESS_FIELDS = ("is_active", "is_staff", "is_superuser", "password")


@receiver(pre_save, sender=User)
def revoke_changed_access(sender, instance, update_fields, raw, **kwargs):
    if raw or not instance.pk or (update_fields and set(ACCESS_FIELDS).isdisjoint(update_fields)):
        return
    old = User.objects.filter(pk=instance.pk).first()
    if old and any(
        getattr(old, k) != getattr(instance, k)
        for k in ACCESS_FIELDS
        if not update_fields or k in update_fields
    ):
        Token.objects.filter(user=instance).delete()
        ApiKey.objects.filter(user=instance, revoked__isnull=True).update(revoked=timezone.now())
        state, _ = AccountState.objects.get_or_create(user=instance)
        AccountState.objects.filter(pk=state.pk).update(generation=F("generation") + 1)


def generation(user):
    return AccountState.objects.filter(user=user).values_list("generation", flat=True).first() or 0


@receiver(user_logged_in)
def remember_generation(sender, request, user, **kwargs):
    request.session["generation"] = generation(user)
    Activity.objects.create(actor=user.username, message="Logowanie", service=True)


@receiver(user_logged_out)
def log_logout(sender, user, **kwargs):
    if user:
        Activity.objects.create(actor=user.username, message="Wylogowanie", service=True)


def current_staff(request):
    if not request.user.is_authenticated:
        raise PermissionDenied
    user = User.objects.filter(pk=request.user.pk, is_staff=True, is_active=True).first()
    if not user or request.session.get("generation", 0) != generation(user):
        raise PermissionDenied
    return user


def manages(user):
    return user.is_active and user.is_staff


class SessionGuard:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated and request.session.get("generation", 0) != generation(
            request.user
        ):
            request.session.flush()
            return JsonResponse({"detail": "Sesja wygasła. Odśwież stronę."}, status=403)
        if (
            not request.user.is_authenticated
            and request.path_info not in ("/login/", "/healthz/")
            and not request.path_info.startswith("/api/")
        ):
            return redirect_to_login(request.get_full_path())
        response = self.get_response(request)
        if request.user.is_authenticated and response.status_code in (403, 409, 500):
            from django.db import DatabaseError

            try:
                route = getattr(request.resolver_match, "url_name", None) or "—"
                Activity.objects.create(
                    actor=request.user.username,
                    service=True,
                    message=f"HTTP {response.status_code} · {request.method} · {route}",
                )
            except DatabaseError:
                pass
        if request.user.is_authenticated or request.path.startswith("/api/"):
            response["Cache-Control"] = "private, no-store"
        return response


class StaffToken(TokenAuthentication):
    def authenticate_credentials(self, key):
        if key.startswith("uco_"):
            token = (
                ApiKey.objects.select_related("user")
                .filter(
                    digest=ApiKey.hash_key(key),
                    revoked__isnull=True,
                    expires__gt=timezone.now(),
                    user__is_staff=True,
                    user__is_active=True,
                )
                .first()
            )
            if not token:
                raise AuthenticationFailed("Nieprawidłowy lub wygasły klucz API.")
            return token.user, token
        user, token = super().authenticate_credentials(key)
        if not user.is_staff or token.created + timedelta(hours=24) <= timezone.now():
            raise AuthenticationFailed("Token wygasł lub został odwołany.")
        return user, token
