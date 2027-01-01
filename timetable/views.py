from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models.deletion import ProtectedError
from rest_framework import viewsets
from rest_framework.authtoken.models import Token
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.decorators import action
from rest_framework.response import Response

from .access import StaffToken
from .dashboard import changed, record
from .models import ClassSession, Lecturer, Room, Semester, StudentGroup, Subject
from .serializers import (
    ClassFilterSerializer,
    ClassSessionSerializer,
    GroupSerializer,
    LecturerSerializer,
    PublicLecturerSerializer,
    RoomSerializer,
    SemesterSerializer,
    SubjectSerializer,
    TimeWindowSerializer,
)
from .services import ScheduleConflict, available_rooms, check_version, save_resource


class ResourceViewSet(viewsets.ModelViewSet):
    def _write(self, method, request, *args, **kwargs):
        data = request.data
        with transaction.atomic():
            if request.auth:
                request.user, request.auth = StaffToken().authenticate(request)
            else:
                request.user = User.objects.get(pk=request.user.pk)
            if not request.user.is_staff or not request.user.is_active:
                raise PermissionDenied
            self.check_permissions(request)
            if request.method != "POST":
                item = self.get_object()
                version = request.headers.get("If-Match", "").strip('"') or (
                    data.get("version") if hasattr(data, "get") else None
                )
                try:
                    check_version(item, version)
                except ScheduleConflict as exc:
                    return Response(
                        {"detail": str(exc.detail), "current": self.get_serializer(item).data},
                        status=409,
                    )
            return method(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        return self._write(super().create, request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        return self._write(super().update, request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        return self._write(super().destroy, request, *args, **kwargs)

    def perform_create(self, serializer):
        operation = "Edytowano" if serializer.instance else "Dodano"
        changed(self.request.user, save_resource(serializer), operation)

    def perform_update(self, serializer):
        self.perform_create(serializer)

    def perform_destroy(self, instance):
        try:
            changed(self.request.user, instance, "Usunięto")
            instance.delete()
        except ProtectedError as exc:
            raise ScheduleConflict("Ten wpis jest używany przez zajęcia w planie.") from exc


class SemesterViewSet(ResourceViewSet):
    queryset = Semester.objects.all()
    serializer_class = SemesterSerializer


class SubjectViewSet(ResourceViewSet):
    queryset = Subject.objects.all()
    serializer_class = SubjectSerializer


class LecturerViewSet(ResourceViewSet):
    queryset = Lecturer.objects.all()

    def get_serializer_class(self):
        return LecturerSerializer if self.request.user.is_staff else PublicLecturerSerializer


class GroupViewSet(ResourceViewSet):
    queryset = StudentGroup.objects.all()
    serializer_class = GroupSerializer


class RoomViewSet(ResourceViewSet):
    queryset = Room.objects.all()
    serializer_class = RoomSerializer

    @action(detail=False, methods=["get"])
    def available(self, request):
        params = TimeWindowSerializer(data=request.query_params)
        params.is_valid(raise_exception=True)
        rooms = available_rooms(**params.validated_data)
        page = self.paginate_queryset(rooms)
        return self.get_paginated_response(self.get_serializer(page, many=True).data)


class ClassSessionViewSet(ResourceViewSet):
    queryset = ClassSession.objects.select_related("semester").all()
    serializer_class = ClassSessionSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action == "list":
            params = ClassFilterSerializer(data=self.request.query_params)
            params.is_valid(raise_exception=True)
            queryset = queryset.filter(**params.validated_data)
        return queryset


class IssueToken(ObtainAuthToken):
    authentication_classes = []
    permission_classes = []

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        with transaction.atomic():
            if not User.objects.filter(
                pk=user.pk, password=user.password, is_active=True, is_staff=True
            ).exists():
                return Response({"detail": "Wymagane konto administratora."}, status=403)
            Token.objects.filter(user=user).delete()
            token = Token.objects.create(user=user)

            record(user, "Wydano token API · 24 h")
        return Response({"token": token.key, "expires_in": 86400})
