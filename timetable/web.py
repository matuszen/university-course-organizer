from urllib.parse import urlencode

from django import forms
from django.contrib.auth.decorators import user_passes_test
from django.core.exceptions import PermissionDenied
from django.db import OperationalError, transaction
from django.db.models.deletion import ProtectedError
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from rest_framework.exceptions import APIException

from .models import ClassSession, Lecturer, Room, Semester, StudentGroup, Subject
from .serializers import (
    ClassSessionSerializer,
    GroupSerializer,
    LecturerSerializer,
    RoomSerializer,
    SemesterSerializer,
    SubjectSerializer,
    TimeWindowSerializer,
)
from .services import available_rooms, save_resource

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
    semester = ResourceChoice(Semester.objects.all(), label="Semestr", required=False)
    weekday = forms.TypedChoiceField(
        choices=[("", "Wszystkie dni"), *DAYS], coerce=int, required=False, label="Dzień"
    )
    group = ResourceChoice(StudentGroup.objects.all(), label="Grupa", required=False)
    lecturer = ResourceChoice(Lecturer.objects.all(), label="Prowadzący", required=False)


class WindowForm(forms.Form):
    semester = ResourceChoice(Semester.objects.all(), label="Semestr")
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
            "weekday": forms.Select(choices=DAYS),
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
        field.widget.attrs["class"] = (
            "form-select" if isinstance(field.widget, forms.Select) else "form-control"
        )
    return form


def errors(form, detail):
    if isinstance(detail, dict):
        for name, messages in detail.items():
            if name == "conflicts":
                resources = {"room": "Sala", "group": "Grupa", "lecturer": "Prowadzący"}
                for conflict in messages:
                    other = ClassSession.objects.select_related("room", "group", "lecturer").get(
                        pk=conflict["class_id"]
                    )
                    key = conflict["resource"]
                    form.add_error(
                        None,
                        format_html(
                            '{} {} – kolizja z <a href="{}">zajęciami {}–{}</a>.',
                            resources[key],
                            label(getattr(other, key)),
                            reverse("class-detail", args=[other.pk]),
                            other.start_time.strftime("%H:%M"),
                            other.end_time.strftime("%H:%M"),
                        ),
                    )
            else:
                for message in messages if isinstance(messages, list) else [messages]:
                    form.add_error(name if name in form.fields else None, str(message))
    else:
        form.add_error(None, str(detail))


def filter_params(params):
    values = {key: params[key] for key in FilterForm.base_fields if key in params}
    if params.get("view") in ("week", "list"):
        values["view"] = params["view"]
    return values


def plan_url(request, **changes):
    return reverse("plan") + "?" + urlencode({**filter_params(request.GET), **changes})


def detail(request, pk):
    session = get_object_or_404(ClassSession, pk=pk)
    window = urlencode(
        {
            "semester": session.semester_id,
            "weekday": session.weekday,
            "start_time": session.start_time.strftime("%H:%M"),
            "end_time": session.end_time.strftime("%H:%M"),
        }
    )
    return render(
        request,
        "timetable/detail.html",
        {
            "session": session,
            "day": dict(DAYS)[session.weekday],
            "window": window,
            "query": urlencode(filter_params(request.GET)),
            "back": plan_url(request),
        },
    )


def plan(request):
    params = request.GET.copy()
    if "semester" not in params:
        today = timezone.localdate()
        semester = Semester.objects.filter(start_date__lte=today, end_date__gte=today).last()
        semester = semester or Semester.objects.last()
        if semester:
            params["semester"] = str(semester.pk)
    form = FilterForm(params)
    sessions = ClassSession.objects.none()
    if form.is_valid():
        filters = {key: value for key, value in form.cleaned_data.items() if value}
        sessions = (
            ClassSession.objects.filter(**filters)
            .select_related("subject", "room", "group", "lecturer", "semester")
            .order_by("weekday", "start_time", "id")
        )
    grouped = {number: [] for number, _ in DAYS}
    for session in sessions:
        grouped[session.weekday].append(session)
    return render(
        request,
        "timetable/plan.html",
        {
            "form": style(form),
            "sessions": sessions,
            "days": [
                (name, grouped[number])
                for number, name in DAYS
                if not params.get("weekday") or str(number) == params["weekday"]
            ],
            "week": params.get("view") == "week",
            "switch": urlencode(
                {
                    **filter_params(params),
                    "view": "list" if params.get("view") == "week" else "week",
                }
            ),
            "has_semesters": Semester.objects.exists(),
            "query": urlencode(filter_params(params)),
            "semester_id": params.get("semester", ""),
            "saved": request.GET.get("saved") == "1",
        },
    )


def rooms(request):
    submitted = any(k in request.GET for k in ("search", "start_time", "end_time"))
    form = WindowForm(request.GET if submitted else None, initial=filter_params(request.GET))
    result = None
    if form.is_bound and form.is_valid():
        serializer = TimeWindowSerializer(data=request.GET)
        if serializer.is_valid():
            result = available_rooms(**serializer.validated_data)
        else:
            errors(form, serializer.errors)
    return render(
        request,
        "timetable/rooms.html",
        {
            "form": style(form),
            "rooms": result,
            "window": urlencode({key: request.GET.get(key, "") for key in WindowForm.base_fields}),
        },
    )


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


def write(request, form, serializer_type, instance, deleting=False):
    if request.method != "POST":
        return False
    try:
        with transaction.atomic():
            if deleting:
                instance.delete()
            elif form.is_valid():
                serializer = serializer_type(instance=instance, data=request.POST)
                serializer.is_valid(raise_exception=True)
                save_resource(serializer)
                return serializer.instance
            else:
                return False
            return True
    except ProtectedError:
        form.add_error(None, "Ten wpis jest używany przez zajęcia w planie.")
    except APIException as exc:
        errors(form, exc.detail)
    except OperationalError as exc:
        if "locked" not in str(exc).lower():
            raise
        form.add_error(None, "Baza jest zajęta. Spróbuj ponownie za chwilę.")
    return False


@user_passes_test(staff_access)
def manage(request, kind="semesters", pk=None, action="list"):
    if kind not in RESOURCES:
        raise Http404
    title, serializer = RESOURCES[kind]
    model = serializer.Meta.model
    context = {
        "links": {k: v[0] for k, v in RESOURCES.items()},
        "kind": kind,
        "title": title,
        "action": action,
    }
    if action == "list":
        context["rows"] = [(item, label(item)) for item in model.objects.all()]
    else:
        instance = get_object_or_404(model, pk=pk) if pk is not None else None
        deleting = action == "delete"
        factory = forms.modelform_factory(
            model,
            fields=serializer.Meta.fields[1:],
            widgets={
                k: forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})
                for k in ("start_date", "end_date")
            },
        )
        data = request.POST if request.method == "POST" else None
        form = forms.Form(data) if deleting else factory(data, instance=instance)
        if write(request, form, serializer, instance, deleting):
            return HttpResponseRedirect(reverse("manage-list", args=[kind]))
        context.update(form=style(form), item=label(instance) if instance else "")
    return render(request, "timetable/manage.html", context)


@user_passes_test(staff_access)
def edit(request, pk=None):
    instance = get_object_or_404(ClassSession, pk=pk) if pk is not None else None
    initial = {key: request.GET[key] for key in SessionForm.base_fields if key in request.GET}
    form = SessionForm(
        request.POST if request.method == "POST" else None,
        instance=instance,
        initial=None if instance else initial,
    )
    if saved := write(request, form, ClassSessionSerializer, instance):
        return HttpResponseRedirect(plan_url(request, semester=saved.semester_id, saved=1))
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
    return render(
        request,
        "timetable/edit.html",
        {
            "form": style(form),
            "back": plan_url(request),
            "editing": pk is not None,
            "missing": missing,
        },
    )


@user_passes_test(staff_access)
def delete(request, pk):
    session = get_object_or_404(ClassSession.objects.select_related("subject"), pk=pk)
    form = forms.Form(request.POST if request.method == "POST" else None)
    semester_id = session.semester_id
    if write(request, form, None, session, True):
        return HttpResponseRedirect(
            plan_url(request, semester=request.GET.get("semester", semester_id), saved=1)
        )
    return render(
        request,
        "timetable/delete.html",
        {"session": session, "form": form, "back": plan_url(request)},
    )
