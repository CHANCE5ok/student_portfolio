from django.db import models
from portfolio.models import StudentProfile
from .private_storage import PrivateDocumentStorage


class Achievement(models.Model):

    ACHIEVEMENT_TYPES = [
        ("certificate", "Сертификат"),
        ("diploma", "Диплом"),
        ("award", "Грамота"),
        ("competition", "Конкурс"),
        ("olympiad", "Олимпиада"),
        ("other", "Другое"),
    ]

    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.CASCADE,
        related_name="achievements",
        verbose_name="Студент"
    )

    title = models.CharField(
        max_length=200,
        verbose_name="Название достижения"
    )

    description = models.TextField(
        blank=True,
        verbose_name="Описание"
    )

    achievement_type = models.CharField(
        max_length=30,
        choices=ACHIEVEMENT_TYPES,
        default="other",
        verbose_name="Тип достижения"
    )

    date_received = models.DateField(
        null=True,
        blank=True,
        verbose_name="Дата получения"
    )

    document = models.FileField(
        upload_to="achievements/",
        storage=PrivateDocumentStorage(),
        blank=True,
        null=True,
        verbose_name="Документ"
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Дата добавления"
    )

    def __str__(self):
        return self.title

    class Meta:
        verbose_name = "Достижение"
        verbose_name_plural = "Достижения"
        ordering = ["-created_at"]
