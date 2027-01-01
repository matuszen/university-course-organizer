import secrets
from datetime import timedelta

from django import forms
from django.core.paginator import Paginator
from django.db import connection, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from rest_framework.authtoken.models import Token

from .access import current_staff
from .models import Activity, ApiKey, ClassSession, Lecturer


def record(user, message, service=False):
    Activity.objects.create(actor=user.username, message=message, service=service)


def changed(user, item, operation):
    if isinstance(item, ClassSession):
        from .web import DAYS

        detail = (
            f"{item.subject.name} · {item.group.name} · sala {item.room.name} · "
            f"{dict(DAYS)[item.weekday]} {item.start_time:%H:%M}–{item.end_time:%H:%M}"
        )
    elif isinstance(item, Lecturer):
        detail = f"Prowadzący · {item.first_name} {item.last_name}"
    else:
        kind = {
            "semester": "Semestr",
            "room": "Sala",
            "subject": "Przedmiot",
            "studentgroup": "Grupa",
        }
        detail = f"{kind[item._meta.model_name]} · {item.name}"
    record(user, f"{operation} · {detail} (#{item.pk})")


class KeyForm(forms.ModelForm):
    class Meta:
        model = ApiKey
        fields = ["name", "scope", "expires"]
        widgets = {
            "expires": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}
            )
        }

    def clean_expires(self):
        value = self.cleaned_data["expires"]
        if value <= timezone.now():
            raise forms.ValidationError("Wybierz przyszły termin.")
        return value


def dashboard(request, context):
    from .web import style

    if context["kind"] == "activity":
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA page_count")
            pages = cursor.fetchone()[0]
            cursor.execute("PRAGMA page_size")
            size = cursor.fetchone()[0]
            cursor.execute("PRAGMA freelist_count")
            free = cursor.fetchone()[0]
        context.update(
            total=pages * size,
            used=(pages - free) * size,
            free=free * size,
            logs=Activity.objects.filter(service=True)[:12],
            page=Paginator(Activity.objects.filter(service=False), 30).get_page(
                request.GET.get("page")
            ),
        )
    else:
        now = timezone.now()
        keys = ApiKey.objects.filter(user=request.user)
        form = KeyForm(
            request.POST if request.method == "POST" else None,
            initial={"expires": now + timedelta(days=30)},
        )
        if request.method == "POST":
            with transaction.atomic():
                actor = current_staff(request)
                if "revoke" in request.POST:
                    pk = request.POST["revoke"]
                    if pk == "legacy":
                        Token.objects.filter(user=actor).delete()
                        name = "API · 24 h"
                    else:
                        if not pk.isdecimal() or len(pk) > 18:
                            raise Http404
                        key = get_object_or_404(keys, pk=pk, revoked__isnull=True)
                        key.revoked = timezone.now()
                        key.save(update_fields=["revoked"])
                        name = key.name
                    record(actor, f"Odwołano klucz · {name}")
                    return redirect(context["return_url"])
                if form.is_valid():
                    secret = "uco_" + secrets.token_urlsafe(32)
                    key = form.save(commit=False)
                    key.user = actor
                    key.digest = ApiKey.hash_key(secret)
                    key.save()
                    record(actor, f"Utworzono klucz · {key.name} · {key.get_scope_display()}")
                    context["secret"] = secret
                    form = KeyForm(initial={"expires": now + timedelta(days=30)})
        legacy = Token.objects.filter(
            user=request.user, created__gt=now - timedelta(days=1)
        ).first()
        context.update(
            form=style(form),
            now=now,
            legacy_expiry=legacy.created + timedelta(days=1) if legacy else None,
            page=Paginator(keys.order_by("-id"), 30).get_page(request.GET.get("page")),
        )
    return render(request, "timetable/manage.html", context)
