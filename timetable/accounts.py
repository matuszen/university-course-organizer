from django import forms
from django.contrib.auth.forms import SetPasswordForm, UserCreationForm
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from .access import current_staff, generation, manages
from .dashboard import record
from .models import AccountEvent

ROLES = [("reader", "Użytkownik"), ("staff", "Administrator")]


class NewAccount(UserCreationForm):
    role = forms.ChoiceField(label="Rola", choices=ROLES)


class ChangeAccount(forms.Form):
    role = forms.ChoiceField(label="Rola", choices=ROLES)
    active = forms.BooleanField(label="Konto aktywne", required=False)


def accounts(request, context, pk, action):
    from .web import style

    if not manages(request.user):
        raise PermissionDenied
    if action == "list":
        page = Paginator(User.objects.order_by("username"), 30).get_page(request.GET.get("page"))
        context.update(
            page=page,
        )
        return render(request, "timetable/manage.html", context)
    if action not in ("new", "edit", "password", "delete"):
        raise PermissionDenied
    data = request.POST if request.method == "POST" else None
    status = 200
    with transaction.atomic():
        actor = current_staff(request)
        if not manages(actor):
            raise PermissionDenied
        target = get_object_or_404(User, pk=pk) if pk is not None else None
        version = generation(target) if target else 0
        if action == "new":
            form = NewAccount(data)
        elif action == "password":
            form = SetPasswordForm(target, data)
        elif action == "delete":
            form = forms.Form(data)
        else:
            form = ChangeAccount(
                data,
                initial={
                    "active": target.is_active,
                    "role": "staff" if target.is_staff else "reader",
                },
            )
        allowed = not target or not (target.pk == actor.pk or target.is_superuser)
        if data is not None:
            event = AccountEvent(actor_id=actor.pk, target_id=pk, operation=action, success=False)
            if not allowed:
                status = 403
            elif target and str(version) != data.get("version"):
                form.add_error(None, "Dostęp zmienił się. Otwórz konto ponownie.")
                status = 409
            elif form.is_valid():
                if action == "password":
                    form.save()
                elif action == "delete":
                    target.delete()
                else:
                    if target:
                        target.is_active = form.cleaned_data["active"]
                    else:
                        target = form.save(commit=False)
                    target.is_staff = form.cleaned_data["role"] == "staff"
                    target.save()
                event.target_id = pk or target.pk
                operation = {
                    "new": "Utworzono konto",
                    "edit": "Zmieniono dostęp",
                    "delete": "Usunięto konto",
                    "password": "Zmieniono hasło",
                }
                record(actor, f"{operation[action]} · {target.username}")
                event.success = True
            event.save()
            if event.success:
                return redirect(context["return_url"])
    if not allowed:
        raise PermissionDenied
    context.update(form=style(form), version=request.POST.get("version", version), item=target)
    return render(request, "timetable/manage.html", context, status=status)
