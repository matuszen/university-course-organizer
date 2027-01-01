from urllib.parse import urlencode

from django import forms
from django.conf import settings
from django.contrib.auth.decorators import user_passes_test
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import OperationalError, transaction
from django.db.models.deletion import ProtectedError
from django.http import Http404, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from django.views.decorators.http import require_POST
from rest_framework.exceptions import APIException

from .access import current_staff, manages
from .accounts import accounts
from .grid import batch
from .models import AccountState, ClassSession, Lecturer, Room, Semester, StudentGroup, Subject
from .serializers import (
    ClassSessionSerializer,
    GroupSerializer,
    LecturerSerializer,
    PreviewSerializer,
    RoomSerializer,
    SemesterSerializer,
    SubjectSerializer,
    TimeWindowSerializer,
)
from .services import ScheduleConflict, available_rooms, check_version, collisions, save_resource

DAYS = [
    (1, "Poniedziałek"),
    (2, "Wtorek"),
    (3, "Środa"),
    (4, "Czwartek"),
    (5, "Piątek"),
    (6, "Sobota"),
    (7, "Niedziela"),
]


def label(instance):
    if isinstance(instance, Lecturer):
        return f"{instance.first_name} {instance.last_name}"
    return instance.name


class ResourceChoice(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return label(obj)


class FilterForm(forms.Form):
    group = ResourceChoice(
        StudentGroup.objects.all(), label="Grupa", empty_label="Wszystkie grupy", required=False
    )
    lecturer = ResourceChoice(
        Lecturer.objects.all(), label="Prowadzący", empty_label="Wszyscy prowadzący", required=False
    )

    room = ResourceChoice(
        Room.objects.all(), label="Sala", empty_label="Wszystkie sale", required=False
    )


class WindowForm(forms.Form):
    weekday = forms.TypedChoiceField(choices=DAYS, coerce=int, label="Dzień")
    start_time = forms.TimeField(
        label="Od",
        input_formats=["%H:%M"],
        widget=forms.TimeInput(
            format="%H:%M",
            attrs={"placeholder": "HH:MM", "pattern": "[0-9]{2}:[0-9]{2}", "inputmode": "numeric"},
        ),
    )
    end_time = forms.TimeField(
        label="Do",
        input_formats=["%H:%M"],
        widget=forms.TimeInput(
            format="%H:%M",
            attrs={"placeholder": "HH:MM", "pattern": "[0-9]{2}:[0-9]{2}", "inputmode": "numeric"},
        ),
    )


class SessionForm(forms.ModelForm):
    class Meta:
        model = ClassSession
        fields = [
            "semester",
            "subject",
            "lecturer",
            "room",
            "group",
            "weekday",
            "start_time",
            "end_time",
        ]
        widgets = {
            "semester": forms.HiddenInput(),
            "weekday": forms.Select(choices=[("", "Wybierz dzień"), *DAYS]),
            "start_time": forms.TimeInput(
                format="%H:%M",
                attrs={
                    "placeholder": "HH:MM",
                    "pattern": "[0-9]{2}:[0-9]{2}",
                    "inputmode": "numeric",
                },
            ),
            "end_time": forms.TimeInput(
                format="%H:%M",
                attrs={
                    "placeholder": "HH:MM",
                    "pattern": "[0-9]{2}:[0-9]{2}",
                    "inputmode": "numeric",
                },
            ),
        }
        field_classes = {
            name: ResourceChoice for name in ("semester", "subject", "lecturer", "room", "group")
        }


def style(form):
    for field in form.fields.values():
        if isinstance(field.widget, forms.CheckboxInput):
            field.widget.attrs["class"] = "form-check-input ms-2"
            continue
        if isinstance(form, SessionForm) and isinstance(field, ResourceChoice):
            field.empty_label = "Wybierz z listy"
        field.widget.attrs["class"] = (
            "form-select" if isinstance(field.widget, forms.Select) else "form-control"
        )
    return form


def staff_access(user):
    if user.is_authenticated and not user.is_staff:
        raise PermissionDenied("Zmiany wymagają konta administratora.")
    return user.is_authenticated and user.is_staff


RESOURCES = {
    "semesters": ("Semestry", SemesterSerializer),
    "subjects": ("Przedmioty", SubjectSerializer),
    "lecturers": ("Prowadzący", LecturerSerializer),
    "rooms": ("Sale", RoomSerializer),
    "groups": ("Grupy", GroupSerializer),
}


def header(request, forced=None, screen="Plan zajęć"):
    terms = list(Semester.objects.order_by("-start_date", "-id"))
    state = (
        AccountState.objects.filter(user=request.user).first()
        if request.user.is_authenticated
        else None
    )
    prefs = state.preferences.copy() if state else request.session.get("preferences", {}).copy()
    today = timezone.localdate()
    selected = forced
    for value in (request.GET.get("semester"), prefs.get("semester")):
        selected = selected or next((t for t in terms if str(t.pk) == value), None)
    selected = selected or next(
        (t for t in terms if t.start_date <= today <= t.end_date), terms[0] if terms else None
    )
    if selected:
        prefs["semester"] = str(selected.pk)
    if request.path == "/" and (
        "clear" in request.GET or any(k in request.GET for k in FilterForm.base_fields)
    ):
        prefs["filters"] = {k: request.GET[k] for k in FilterForm.base_fields if request.GET.get(k)}
    if (
        request.method == "GET"
        and not (settings.MAINTENANCE_FILE and settings.MAINTENANCE_FILE.exists())
        and selected
        and not (request.path.startswith("/classes/") and not forced)
    ):
        if request.user.is_authenticated:
            if not state or prefs != state.preferences:
                AccountState.objects.update_or_create(
                    user=request.user, defaults={"preferences": prefs}
                )
        elif request.GET and request.session.get("preferences") != prefs:
            request.session["preferences"] = prefs
    suffix = f"?semester={selected.pk}" if selected else ""
    return dict(terms=terms, term=selected, suffix=suffix, screen=screen, prefs=prefs)


def plan_url(request, term, **changes):
    params = {
        key: request.GET[key] for key in (*FilterForm.base_fields, "view") if request.GET.get(key)
    }
    if term:
        params["semester"] = term.pk
    return reverse("plan") + "?" + urlencode({**params, **changes})


def detail(request, pk):
    item = get_object_or_404(
        ClassSession.objects.select_related("semester", "subject", "lecturer", "room", "group"),
        pk=pk,
    )
    back = plan_url(request, item.semester)
    window = urlencode(
        dict(
            semester=item.semester_id,
            weekday=item.weekday,
            start_time=item.start_time.strftime("%H:%M"),
            end_time=item.end_time.strftime("%H:%M"),
        )
    )
    return render(
        request,
        "timetable/detail.html",
        dict(
            header(request, item.semester, "Szczegóły zajęć"),
            session=item,
            day=dict(DAYS)[item.weekday],
            window=window,
            query=back.split("?")[1],
            back=back,
        ),
    )


def minutes(value):
    return value.hour * 60 + value.minute + value.second / 60


def layout(sessions):
    start = min([8] + [s.start_time.hour for s in sessions])
    end = max(
        [18] + [s.end_time.hour + bool(s.end_time.minute or s.end_time.second) for s in sessions]
    )
    days = []
    for number, name in DAYS:
        items = [s for s in sessions if s.weekday == number]
        lanes = []
        cluster_start = 0
        for position, item in enumerate(items):
            if lanes and max(lanes) <= item.start_time:
                for other in items[cluster_start:position]:
                    other.columns = len(lanes)
                lanes = []
                cluster_start = position
            col = next((i for i, t in enumerate(lanes) if t <= item.start_time), len(lanes))
            lanes[col : col + 1] = [item.end_time]
            item.col = col
        for item in items[cluster_start:]:
            item.columns = len(lanes)
        for item in items:
            item.top = minutes(item.start_time) - start * 60
            item.duration = minutes(item.end_time) - minutes(item.start_time)
            item.left = 100 * item.col / item.columns
            item.width = 100 / item.columns
        days.append((number, name, items))
    return dict(days=days, hours=range(start, end), start=start, height=(end - start) * 60)


def plan(request):
    context = header(request)
    term = context["term"]
    params = context["prefs"].get("filters", {}).copy()
    form = FilterForm(params, auto_id="filter_%s")
    if not form.is_valid() and not any(k in request.GET for k in FilterForm.base_fields):
        params = {k: v for k, v in params.items() if k not in form.errors}
        form = FilterForm(params, auto_id="filter_%s")
    sessions = []
    if term and form.is_valid():
        filters = {k: v for k, v in form.cleaned_data.items() if v}
        sessions = list(
            ClassSession.objects.filter(semester=term, **filters)
            .select_related("subject", "lecturer", "group", "room")
            .order_by("weekday", "start_time", "id")
        )
    week = request.GET.get("view") != "list"
    params.update(semester=term.pk if term else "", view="week" if week else "list")
    context.update(
        layout(sessions),
        sessions=sessions,
        form=style(form),
        week=week,
        query=urlencode(params),
        switch=urlencode(dict(params, view="list" if week else "week")),
        saved=request.GET.get("saved"),
    )
    return render(request, "timetable/plan.html", context)


def rooms(request):
    context = header(request, screen="Wolne sale")
    term = context["term"]
    submitted = any(k in request.GET for k in ("search", "start_time", "end_time"))
    params = {k: request.GET[k] for k in WindowForm.base_fields if k in request.GET}
    form = WindowForm(params if submitted else None, initial=params, auto_id="window_%s")
    result = None
    if term and form.is_bound and form.is_valid():
        params["semester"] = term.pk
        serializer = TimeWindowSerializer(data=params)
        if serializer.is_valid():
            result = available_rooms(**serializer.validated_data)
        else:
            errors(form, serializer.errors)
    context.update(form=style(form), rooms=result, window=urlencode(params))
    return render(request, "timetable/rooms.html", context)


def conflict_messages(conflicts):
    items = ClassSession.objects.select_related("room", "group", "lecturer").in_bulk(
        {c["class_id"] for c in conflicts}
    )
    days = ["poniedziałek", "wtorek", "środę", "czwartek", "piątek", "sobotę", "niedzielę"]
    for c in conflicts:
        other = items.get(c["class_id"])
        key = c["resource"]
        title = {"room": "Sala", "group": "Grupa", "lecturer": "Prowadzący"}[key]
        if other:
            day = days[other.weekday - 1]
            prep = "we" if other.weekday == 2 else "w"
            yield (
                key,
                other,
                (
                    f"{title} {label(getattr(other, key))} ma już zajęcia {prep} {day} "
                    f"od {other.start_time:%H:%M} do {other.end_time:%H:%M}."
                ),
            )
        else:
            yield key, None, "Plan zmienił się. Sprawdź ponownie."


def errors(form, detail):
    if not isinstance(detail, dict):
        form.add_error(None, str(detail))
        return
    for name, messages in detail.items():
        if name == "conflicts":
            for key, other, message in conflict_messages(messages):
                if other:
                    message = format_html(
                        '{} <a href="{}">Zobacz termin</a>',
                        message,
                        reverse("class-detail", args=[other.pk]),
                    )
                form.add_error(key if key in form.fields else None, message)
        elif name != "semester_id":
            for message in messages if isinstance(messages, list) else [messages]:
                form.add_error(name if name in form.fields else None, str(message))


@require_POST
@user_passes_test(staff_access)
def preview(request):
    current_staff(request)
    data = {k: v for k, v in request.POST.items() if v}
    serializer = PreviewSerializer(data=data)
    if not serializer.is_valid():
        return JsonResponse({"errors": serializer.errors})
    args = serializer.validated_data
    if args.get("editing") and args["editing"].semester_id != args["semester"].pk:
        return JsonResponse({"errors": {"semester": ["Sprawdź semestr zajęć."]}})
    result = {}
    for key, _, message in conflict_messages(collisions(**args)):
        result.setdefault(key, []).append(message)
    return JsonResponse({"errors": result})


def write(request, form, serializer_type, instance, context, deleting=False):
    context["version"] = request.POST.get("version", getattr(instance, "version", ""))
    if request.method != "POST":
        return
    data = request.POST
    try:
        with transaction.atomic():
            current_staff(request)
            if instance:
                instance = type(instance).objects.filter(pk=instance.pk).first()
                if not instance:
                    raise ScheduleConflict("Wpis został usunięty.")
                try:
                    check_version(instance, data.get("version"))
                except ScheduleConflict:
                    context.update(current=serializer_type(instance).data)
                    context["comparison"] = [
                        (
                            instance._meta.get_field(field).verbose_name,
                            label(value) if hasattr(value, "pk") else value,
                        )
                        for field in serializer_type.Meta.fields[2:]
                        for value in [getattr(instance, field)]
                    ]
                    raise
            if deleting:
                instance.delete()
                return True
            if serializer_type is ClassSessionSerializer:
                term = context["term"]
                if (
                    not term
                    or str(term.pk) != data.get("semester")
                    or not Semester.objects.filter(pk=term.pk).exists()
                ):
                    form.add_error(None, "Semestr zmienił się lub został usunięty. Odśwież plan.")
                    return
            if form.is_valid():
                serializer = serializer_type(instance=instance, data=data)
                serializer.is_valid(raise_exception=True)
                return save_resource(serializer)
    except ProtectedError:
        form.add_error(None, "Ten wpis jest używany przez zajęcia w planie.")
    except APIException as exc:
        errors(form, exc.detail)
        if isinstance(exc, ScheduleConflict):
            context["status"] = 409
    except OperationalError as exc:
        if "locked" not in str(exc).lower():
            raise
        context["status"] = 503
        form.add_error(None, "Baza jest zajęta. Spróbuj ponownie za chwilę.")


@user_passes_test(staff_access)
def manage(request, kind="semesters", pk=None, action="list"):
    links = {k: v[0] for k, v in RESOURCES.items()}
    if manages(request.user):
        links["accounts"] = "Konta"
    if kind == "accounts" and kind not in links:
        raise PermissionDenied
    if kind not in links:
        raise Http404
    context = header(request, screen=links[kind])
    target = reverse("manage-list", args=[kind]) + context["suffix"]
    context.update(links=links, kind=kind, title=links[kind], action=action, return_url=target)
    if kind == "accounts":
        return accounts(request, context, pk, action)
    serializer = RESOURCES[kind][1]
    model = serializer.Meta.model
    factory = forms.modelform_factory(
        model,
        fields=serializer.Meta.fields[2:],
        widgets={
            k: forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})
            for k in ("start_date", "end_date")
        },
    )
    if action == "list":
        if request.method == "POST":
            return batch(request, serializer)
        page = Paginator(model.objects.all(), 30).get_page(request.GET.get("page"))
        context.update(
            page=page,
            rows=[factory(instance=item, auto_id=False) for item in page],
            blank=factory(auto_id=False),
        )
    else:
        instance = get_object_or_404(model, pk=pk) if pk is not None else None
        deleting = action == "delete"
        data = request.POST if request.method == "POST" else None
        form = forms.Form(data) if deleting else factory(data, instance=instance)
        if write(request, form, serializer, instance, context, deleting):
            return HttpResponseRedirect(target)
        context.update(form=style(form), item=label(instance) if instance else "")
    return render(request, "timetable/manage.html", context, status=context.get("status", 200))


@user_passes_test(staff_access)
def edit(request, pk=None):
    item = get_object_or_404(ClassSession, pk=pk) if pk else None
    context = header(
        request, item.semester if item else None, "Edytuj zajęcia" if item else "Dodaj zajęcia"
    )
    term = context["term"]
    initial = {key: request.GET[key] for key in SessionForm.base_fields if key in request.GET}
    initial["semester"] = term.pk if term else None
    form = SessionForm(
        request.POST if request.method == "POST" else None,
        instance=item,
        initial=None if item else initial,
    )
    if saved := write(request, form, ClassSessionSerializer, item, context):
        return HttpResponseRedirect(plan_url(request, term, saved=saved.pk))
    missing = [
        title
        for model, title in [
            (Semester, "semestr"),
            (Subject, "przedmiot"),
            (Lecturer, "prowadzący"),
            (Room, "sala"),
            (StudentGroup, "grupa"),
        ]
        if not model.objects.exists()
    ]
    context.update(form=style(form), back=plan_url(request, term), editing=pk, missing=missing)
    return render(request, "timetable/edit.html", context, status=context.get("status", 200))


@user_passes_test(staff_access)
def delete(request, pk):
    item = get_object_or_404(ClassSession.objects.select_related("subject", "semester"), pk=pk)
    context = header(request, item.semester, "Usuń zajęcia")
    form = forms.Form(request.POST if request.method == "POST" else None)
    if write(request, form, ClassSessionSerializer, item, context, True):
        return HttpResponseRedirect(plan_url(request, item.semester, saved="deleted"))
    context.update(session=item, form=form, back=plan_url(request, item.semester))
    return render(request, "timetable/delete.html", context, status=context.get("status", 200))
