from django.db import models
from portfolio.models import PortfolioPostStorage, StudentProfile


class Project(models.Model):

    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.CASCADE,
        related_name="projects",
        verbose_name="Студент"
    )

    title = models.CharField(
        max_length=200,
        verbose_name="Название проекта"
    )

    description = models.TextField(
        verbose_name="Описание проекта"
    )

    technologies = models.CharField(
        max_length=300,
        blank=True,
        verbose_name="Используемые технологии"
    )

    tags = models.CharField(
        max_length=300,
        blank=True,
        verbose_name="Метки"
    )

    zin_stamp = models.CharField(
        max_length=20,
        choices=[("study", "УЧЁБА"), ("pet", "PET-PROJECT"), ("ui", "UI"), ("code", "КОД")],
        default="study",
        verbose_name="Штамп проекта в зине",
    )

    image = models.ImageField(
        upload_to="projects/",
        blank=True,
        null=True,
        verbose_name="Изображение проекта"
    )

    project_link = models.URLField(
        blank=True,
        verbose_name="Ссылка на проект"
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Дата добавления"
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="Последнее обновление"
    )

    def __str__(self):
        return self.title

    @property
    def cover_image(self):
        cover = self.media.filter(is_cover=True, kind="image").first()
        return cover.file if cover else self.image

    @property
    def tag_list(self):
        return [tag.strip() for tag in self.tags.split(",") if tag.strip()]

    class Meta:
        verbose_name = "Проект"
        verbose_name_plural = "Проекты"
        ordering = ["-created_at"]


class ProjectMedia(models.Model):
    KIND_CHOICES = [("image", "Изображение"), ("video", "Видео")]
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="media", verbose_name="Проект")
    file = models.FileField(storage=PortfolioPostStorage(), upload_to="project_media/", verbose_name="Файл")
    kind = models.CharField(max_length=10, choices=KIND_CHOICES, verbose_name="Тип")
    caption = models.CharField(max_length=180, blank=True, verbose_name="Подпись")
    position = models.PositiveSmallIntegerField(default=0, verbose_name="Порядок")
    is_cover = models.BooleanField(default=False, verbose_name="Обложка проекта")

    class Meta:
        ordering = ["position", "pk"]
        verbose_name = "Медиа проекта"
        verbose_name_plural = "Медиа проектов"

    def __str__(self):
        return self.caption or self.file.name.rsplit("/", 1)[-1]
