from datetime import timedelta

from django.contrib.auth.models import User
from django.contrib.auth.signals import user_logged_in
from django.core.exceptions import PermissionDenied
from django.db.models import F
from django.db.models.signals import pre_save
from django.dispatch import receiver
from django.http import JsonResponse
from django.utils import timezone
from rest_framework.authentication import TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import AuthenticationFailed

from .models import AccountState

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
        state, _ = AccountState.objects.get_or_create(user=instance)
        AccountState.objects.filter(pk=state.pk).update(generation=F("generation") + 1)


def generation(user):
    return AccountState.objects.filter(user=user).values_list("generation", flat=True).first() or 0


@receiver(user_logged_in)
def remember_generation(sender, request, user, **kwargs):
    request.session["generation"] = generation(user)


def current_staff(request):
    if not request.user.is_authenticated:
        raise PermissionDenied
    user = User.objects.filter(pk=request.user.pk, is_staff=True, is_active=True).first()
    if not user or request.session.get("generation", 0) != generation(user):
        raise PermissionDenied
    return user


def manages(user):
    return user.is_staff and user.has_perm("timetable.manage_accounts")


class SessionGuard:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated and request.session.get("generation", 0) != generation(
            request.user
        ):
            request.session.flush()
            return JsonResponse({"detail": "Sesja wygasła. Odśwież stronę."}, status=403)
        response = self.get_response(request)
        if request.user.is_authenticated or request.path.startswith("/api/"):
            response["Cache-Control"] = "private, no-store"
        return response


class StaffToken(TokenAuthentication):
    def authenticate_credentials(self, key):
        user, token = super().authenticate_credentials(key)
        if not user.is_staff or token.created + timedelta(hours=24) <= timezone.now():
            raise AuthenticationFailed("Token wygasł lub został odwołany.")
        return user, token
