import json
from uuid import uuid4

from django.db import transaction
from django.db.models.deletion import ProtectedError
from django.http import JsonResponse
from rest_framework.exceptions import APIException, ValidationError

from .access import current_staff
from .dashboard import changed
from .models import Lecturer
from .services import ScheduleConflict, check_version, save_resource, validate_schedule


def parse_rows(request):
    try:
        rows = json.loads(request.body)
    except (ValueError, RecursionError):
        rows = None
    if not isinstance(rows, list) or not 1 <= len(rows) <= 50:
        raise ValidationError({"detail": "Wyślij od 1 do 50 wierszy."})
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValidationError({"detail": "Nieprawidłowy wiersz."})
        pk = row.get("id")
        if pk is not None:
            if type(pk) is not int or not 0 < pk < 2**63 or pk in seen:
                raise ValidationError({"detail": "Nieprawidłowy lub powtórzony identyfikator."})
            seen.add(pk)
        if "delete" in row and (not pk or row["delete"] is not True):
            raise ValidationError({"detail": "Nieprawidłowe usunięcie."})
    return rows


def batch(request, serializer):
    model = serializer.Meta.model
    index = 0
    current = None
    terms = set()
    positions = {}
    try:
        rows = parse_rows(request)
        with transaction.atomic():
            current_staff(request)
            items = model.objects.in_bulk([r["id"] for r in rows if r.get("id")])
            # Tymczasowe wartości umożliwiają zamianę dwóch unikatowych nazw.
            key = "email" if model is Lecturer else "name"
            for index, row in enumerate(rows):
                if not row.get("id"):
                    continue
                item = items.get(row["id"])
                if not item:
                    raise ScheduleConflict("Wpis został usunięty.")
                current = serializer(item).data
                check_version(item, row.get("version"))
                current = None
                positions[item.pk] = index
                if row.get("delete"):
                    changed(request.user, item, "Usunięto")
                    item.delete()
                else:
                    model.objects.filter(pk=item.pk).update(**{key: uuid4().hex})
            for index in range(len(rows)):
                row = rows[index]
                if row.get("delete"):
                    continue
                obj = serializer(items.get(row.get("id")), data=row)
                obj.is_valid(raise_exception=True)
                saved = save_resource(obj, terms)
                changed(request.user, saved, "Edytowano" if row.get("id") else "Dodano")
            if terms:
                validate_schedule(semester_ids=terms)
    except ProtectedError:
        return JsonResponse(
            {"index": index, "errors": {"detail": "Wpis jest używany w planie."}}, status=409
        )
    except APIException as exc:
        errors = exc.detail if isinstance(exc.detail, dict) else {"detail": exc.detail}
        if "semester_id" in errors:
            index = positions[int(errors["semester_id"])]
            errors = {"start_date": errors.get("detail") or errors.get("weekday")}
        return JsonResponse(
            {"index": index, "errors": errors, "current": current}, status=exc.status_code
        )
    return JsonResponse({"saved": True})
