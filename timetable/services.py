from collections import defaultdict

from rest_framework.exceptions import APIException, ValidationError

from .models import ClassSession, Semester


class ScheduleConflict(APIException):
    status_code = 409
    default_detail = "Termin koliduje z istniejącym planem."
    default_code = "schedule_conflict"

    def __init__(self, detail=None, code=None):
        super().__init__(detail, code)
        if isinstance(detail, dict):
            self.detail = detail


def occurs_between(start_date, end_date, weekday):
    return (weekday - start_date.isoweekday()) % 7 <= (end_date - start_date).days


def overlapping_sessions(semester, weekday, start_time, end_time):
    candidates = ClassSession.objects.select_related("semester").filter(
        weekday=weekday,
        start_time__lt=end_time,
        end_time__gt=start_time,
        semester__start_date__lte=semester.end_date,
        semester__end_date__gte=semester.start_date,
    )
    return [
        session
        for session in candidates
        if occurs_between(
            max(semester.start_date, session.semester.start_date),
            min(semester.end_date, session.semester.end_date),
            weekday,
        )
    ]


RESOURCES = ("room", "lecturer", "group")


def collisions(semester, weekday, start_time, end_time, editing=None, **resources):
    return [
        {"resource": key, "class_id": other.pk}
        for other in overlapping_sessions(semester, weekday, start_time, end_time)
        if not editing or other.pk != editing.pk
        for key in RESOURCES
        if key in resources and getattr(other, key + "_id") == resources[key].pk
    ]


def validate_schedule(changed_session=None, semester_ids=None):
    if changed_session:
        session = changed_session
        if not occurs_between(
            session.semester.start_date, session.semester.end_date, session.weekday
        ):
            raise ValidationError({"weekday": "Ten dzień nie występuje w semestrze."})
        args = {
            k: getattr(session, k)
            for k in (*RESOURCES, "semester", "weekday", "start_time", "end_time")
        }
        conflicts = collisions(**args, editing=session)
        if conflicts:
            raise ScheduleConflict({"detail": "Kolizja terminów zajęć.", "conflicts": conflicts})
        return
    buckets = defaultdict(list)
    sessions = ClassSession.objects.select_related("semester").order_by("start_time")
    if semester_ids:
        from django.db.models import Q

        ranges = Q()
        for start, end in Semester.objects.filter(pk__in=semester_ids).values_list(
            "start_date", "end_date"
        ):
            ranges |= Q(semester__start_date__lte=end, semester__end_date__gte=start)
        sessions = sessions.filter(ranges)
    for item in sessions:
        term = item.semester
        if not occurs_between(term.start_date, term.end_date, item.weekday):
            raise ValidationError(
                {
                    "weekday": "Ten dzień nie występuje w zakresie dat semestru.",
                    "semester_id": term.pk,
                }
            )
        conflicts = []
        for key in RESOURCES:
            index = (item.weekday, key, getattr(item, key + "_id"))
            active = [x for x in buckets[index] if x.end_time > item.start_time]
            for other in active:
                if semester_ids and {term.pk, other.semester_id}.isdisjoint(semester_ids):
                    continue
                if occurs_between(
                    max(term.start_date, other.semester.start_date),
                    min(term.end_date, other.semester.end_date),
                    item.weekday,
                ):
                    changed = not semester_ids or term.pk in semester_ids
                    conflicts.append(
                        {"resource": key, "class_id": other.pk if changed else item.pk}
                    )
                    affected = term.pk if changed else other.semester_id
            buckets[index] = [*active, item]
        if conflicts:
            raise ScheduleConflict(
                {
                    "detail": "Kolizja terminów zajęć.",
                    "conflicts": conflicts,
                    "semester_id": affected,
                }
            )


def check_version(instance, value):
    if str(instance.version) != str(value):
        raise ScheduleConflict("Wpis zmienił się. Porównaj dane przed ponownym zapisem.")


def save_resource(serializer, changed_terms=None):
    old = serializer.instance
    dates = isinstance(old, Semester) and any(
        k in serializer.validated_data and getattr(old, k) != serializer.validated_data[k]
        for k in ("start_date", "end_date")
    )
    item = serializer.save(version=old.version + 1 if old else 1)
    if isinstance(item, ClassSession):
        validate_schedule(item)
    elif dates:
        if changed_terms is None:
            validate_schedule(semester_ids={item.pk})
        else:
            changed_terms.add(item.pk)
    return item


def available_rooms(**window):
    from .models import Room

    return Room.objects.exclude(pk__in=[s.room_id for s in overlapping_sessions(**window)])
