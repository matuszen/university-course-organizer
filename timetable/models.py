from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Versioned(models.Model):
    version = models.PositiveBigIntegerField(default=1, editable=False)

    class Meta:
        abstract = True


class Semester(Versioned):
    name = models.CharField("nazwa", max_length=100, unique=True)
    start_date = models.DateField("początek")
    end_date = models.DateField("koniec")

    class Meta:
        ordering = ["start_date", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_date__gte=models.F("start_date")),
                name="semester_dates_ordered",
            )
        ]


class Subject(Versioned):
    name = models.CharField("nazwa", max_length=150, unique=True)

    class Meta:
        ordering = ["name", "id"]


class Lecturer(Versioned):
    first_name = models.CharField("imię", max_length=100)
    last_name = models.CharField("nazwisko", max_length=100)
    email = models.EmailField("e-mail", unique=True)

    class Meta:
        ordering = ["last_name", "first_name", "id"]


class Room(Versioned):
    name = models.CharField("nazwa", max_length=100, unique=True)

    class Meta:
        ordering = ["name", "id"]


class StudentGroup(Versioned):
    name = models.CharField("nazwa", max_length=100, unique=True)

    class Meta:
        ordering = ["name", "id"]


class ClassSession(Versioned):
    semester = models.ForeignKey(Semester, on_delete=models.PROTECT, verbose_name="semestr")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, verbose_name="przedmiot")
    lecturer = models.ForeignKey(Lecturer, on_delete=models.PROTECT, verbose_name="prowadzący")
    room = models.ForeignKey(Room, on_delete=models.PROTECT, verbose_name="sala")
    group = models.ForeignKey(StudentGroup, on_delete=models.PROTECT, verbose_name="grupa")
    weekday = models.PositiveSmallIntegerField(
        "dzień tygodnia", validators=[MinValueValidator(1), MaxValueValidator(7)]
    )
    start_time = models.TimeField("godzina rozpoczęcia")
    end_time = models.TimeField("godzina zakończenia")

    class Meta:
        ordering = ["semester__start_date", "semester_id", "weekday", "start_time", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_time__gt=models.F("start_time")),
                name="class_times_ordered",
            ),
            models.CheckConstraint(
                condition=models.Q(weekday__gte=1, weekday__lte=7), name="class_weekday_valid"
            ),
        ]
        indexes = [models.Index(fields=["weekday", "start_time", "end_time"])]


class LoginWindow(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    minute = models.PositiveBigIntegerField(db_index=True)
    count = models.PositiveSmallIntegerField(default=0)


class AccountState(models.Model):
    user = models.OneToOneField("auth.User", on_delete=models.CASCADE)
    generation = models.PositiveBigIntegerField(default=0)
    preferences = models.JSONField(default=dict)

    class Meta:
        permissions = [("manage_accounts", "Zarządzanie kontami")]


class AccountEvent(models.Model):
    actor_id = models.PositiveBigIntegerField()
    target_id = models.PositiveBigIntegerField(null=True)
    created = models.DateTimeField(auto_now_add=True)
    operation = models.CharField(max_length=20)
    success = models.BooleanField()


class ApiKey(models.Model):
    user = models.ForeignKey("auth.User", on_delete=models.CASCADE)
    name = models.CharField("Nazwa klucza", max_length=60)
    digest = models.CharField(max_length=64, unique=True)
    scope = models.CharField(
        "Uprawnienia",
        max_length=10,
        choices=[("read", "Tylko odczyt"), ("write", "Odczyt i zapis")],
        default="read",
    )
    created = models.DateTimeField(auto_now_add=True)
    expires = models.DateTimeField("Wygaśnięcie (czas polski)")
    revoked = models.DateTimeField(null=True)

    @staticmethod
    def hash_key(key):
        import hashlib

        return hashlib.sha256(key.encode()).hexdigest()


class Activity(models.Model):
    created = models.DateTimeField(auto_now_add=True)
    actor = models.CharField(max_length=150)
    message = models.TextField()
    service = models.BooleanField(default=False)

    class Meta:
        ordering = ["-id"]
