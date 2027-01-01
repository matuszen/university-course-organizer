from django.contrib.auth.views import LoginView, LogoutView
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from timetable import accounts, guard, web
from timetable.views import (
    ClassSessionViewSet,
    GroupViewSet,
    IssueToken,
    LecturerViewSet,
    RoomViewSet,
    SemesterViewSet,
    SubjectViewSet,
)

router = DefaultRouter()
router.register("semesters", SemesterViewSet)
router.register("subjects", SubjectViewSet)
router.register("lecturers", LecturerViewSet)
router.register("rooms", RoomViewSet)
router.register("groups", GroupViewSet)
router.register("classes", ClassSessionViewSet)


class OrganizerLogin(LoginView):
    template_name = "timetable/login.html"

    def get_context_data(self, **kwargs):
        return super().get_context_data(**web.header(self.request, screen="Logowanie"), **kwargs)


urlpatterns = [
    path("account/revoke/", accounts.revoke_own_token, name="own-revoke"),
    path("healthz/", guard.health, name="health"),
    path(
        "manage/accounts/<int:pk>/password/",
        web.manage,
        {"kind": "accounts", "action": "password"},
        name="password",
    ),
    path(
        "manage/accounts/<int:pk>/revoke/",
        web.manage,
        {"kind": "accounts", "action": "revoke"},
        name="revoke",
    ),
    path("classes/validate/", web.preview, name="preview"),
    path("manage/", web.manage, name="manage"),
    path("manage/<slug:kind>/", web.manage, name="manage-list"),
    path("manage/<slug:kind>/new/", web.manage, {"action": "new"}, name="manage-new"),
    path("manage/<slug:kind>/<int:pk>/edit/", web.manage, {"action": "edit"}, name="manage-edit"),
    path(
        "manage/<slug:kind>/<int:pk>/delete/",
        web.manage,
        {"action": "delete"},
        name="manage-delete",
    ),
    path("", web.plan, name="plan"),
    path("rooms/available/", web.rooms, name="available-rooms"),
    path("classes/<int:pk>/", web.detail, name="class-detail"),
    path("classes/new/", web.edit, name="class-create"),
    path("classes/<int:pk>/edit/", web.edit, name="class-edit"),
    path("classes/<int:pk>/delete/", web.delete, name="class-delete"),
    path("login/", OrganizerLogin.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("api/v1/auth/token/", IssueToken.as_view(), name="api-token"),
    path("api/v1/", include(router.urls)),
]
