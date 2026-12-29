import uuid

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.db import models
from django.utils.functional import cached_property
from django.utils.deconstruct import deconstructible
from django.contrib.auth.models import User


class Specialty(models.Model):
    name = models.CharField(
        max_length=200,
        unique=True,
        verbose_name="Название специальности"
    )

    description = models.TextField(
        blank=True,
        verbose_name="Описание"
    )

    is_active = models.BooleanField(
        default=True,
        verbose_name="Активна"
    )

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "Специальность"
        verbose_name_plural = "Специальности"
        ordering = ["name"]


class Skill(models.Model):
    name = models.CharField(
        max_length=100,
        unique=True,
        verbose_name="Название навыка"
    )

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "Навык"
        verbose_name_plural = "Навыки"
        ordering = ["name"]


class StudentProfile(models.Model):
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, verbose_name="Публичный идентификатор")
    review_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, verbose_name="Закрытая ссылка для отзыва")
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="student_profile",
        verbose_name="Пользователь"
    )

    middle_name = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Отчество"
    )

    photo = models.ImageField(
        upload_to="profiles/",
        blank=True,
        null=True,
        verbose_name="Фотография"
    )

    specialty = models.ForeignKey(
        Specialty,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="students",
        verbose_name="Специальность"
    )

    skills = models.ManyToManyField(
        Skill,
        blank=True,
        related_name="students",
        verbose_name="Навыки"
    )

    course = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        verbose_name="Курс"
    )

    group_name = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="Группа"
    )

    admission_year = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        verbose_name="Год поступления"
    )

    bio = models.TextField(
        blank=True,
        verbose_name="О себе"
    )

    city = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Город"
    )

    phone = models.CharField(
        max_length=20,
        blank=True,
        verbose_name="Телефон"
    )

    is_public = models.BooleanField(
        default=False,
        verbose_name="Публичное портфолио"
    )
    is_demo = models.BooleanField(default=False, verbose_name="Демонстрационный профиль")

    page_title = models.CharField(max_length=80, blank=True, verbose_name="Заголовок личной страницы")
    page_tagline = models.CharField(max_length=180, blank=True, verbose_name="Подпись страницы")
    page_status = models.CharField(max_length=120, blank=True, verbose_name="Статус")
    open_to_internships = models.BooleanField(default=False, verbose_name="Открыт к стажировкам")
    contact_email = models.EmailField(blank=True, verbose_name="Публичная почта")
    telegram_url = models.URLField(blank=True, verbose_name="Ссылка на Telegram")
    github_url = models.URLField(blank=True, verbose_name="Ссылка на GitHub")
    page_theme = models.CharField(max_length=20, default="paper", choices=[
        ("paper", "Кремовая бумага"), ("library", "Читальный зал"),
        ("garden", "Цветочный дневник"), ("risograph", "Алый ризограф"),
        ("emo", "Эмо-зин · ночной дневник"),
        ("pop", "Поп-панк · яркий плакат"),
        ("cottage", "Cottagecore · полевой журнал"),
    ], verbose_name="Тема")
    page_accent = models.CharField(max_length=20, default="rose", choices=[
        ("rose", "Алый"), ("gold", "Золотой"), ("mint", "Мятный"),
        ("lavender", "Лавандовый"), ("blue", "Синий"),
    ], verbose_name="Цвет акцента")
    page_custom_accent = models.CharField(max_length=7, default="#9E1B32", verbose_name="Свой цвет акцента")
    page_custom_background = models.CharField(max_length=7, default="#F4EFE6", verbose_name="Свой цвет фона")
    page_art = models.ImageField(upload_to="page_art/", blank=True, null=True, verbose_name="Рисунок личной страницы")
    page_layout = models.CharField(max_length=20, default="sidebar", choices=[
        ("sidebar", "Боковая колонка"), ("stack", "Журнал"), ("collage", "Коллаж"),
    ], verbose_name="Расположение")
    page_decoration = models.CharField(max_length=20, default="sparkles", choices=[
        ("sparkles", "Искры"), ("flowers", "Цветы"), ("hearts", "Сердца"),
        ("stars", "Звёзды"), ("none", "Без украшений"),
    ], verbose_name="Украшения")
    page_blocks = models.JSONField(default=list, blank=True, verbose_name="Блоки страницы")

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Дата создания"
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="Последнее обновление"
    )

    def __str__(self):
        return f"{self.user.first_name} {self.user.last_name}".strip() or self.user.username

    class Meta:
        verbose_name = "Профиль студента"
        verbose_name_plural = "Профили студентов"


class GuestbookEntry(models.Model):
    profile = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name="guestbook_entries", verbose_name="Страница")
    author_name = models.CharField(max_length=50, verbose_name="Имя")
    message = models.CharField(max_length=600, verbose_name="Сообщение")
    is_approved = models.BooleanField(default=False, verbose_name="Одобрено владельцем")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Дата")

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Запись гостевой книги"
        verbose_name_plural = "Гостевые книги"

    def __str__(self):
        return f"{self.author_name}: {self.message[:40]}"


@deconstructible
class PortfolioPostStorage(FileSystemStorage):
    """Keep post media behind an owner/publication checked view."""

    def __init__(self):
        super().__init__()

    @cached_property
    def base_location(self):
        return self._value_or_setting(self._location, settings.PRIVATE_MEDIA_ROOT)


class PortfolioPost(models.Model):
    CATEGORY_CHOICES = [
        ("project", "Проект или кейс"),
        ("coursework", "Учебная работа"),
        ("process", "Процесс работы"),
        ("event", "Событие или конкурс"),
        ("practice", "Практика или стажировка"),
        ("music", "Музыка / альбом"),
        ("note", "Заметка"),
        ("other", "Другое"),
    ]

    profile = models.ForeignKey(
        StudentProfile,
        on_delete=models.CASCADE,
        related_name="portfolio_posts",
        verbose_name="Профиль студента",
    )
    title = models.CharField(max_length=140, verbose_name="Заголовок")
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="project", verbose_name="Категория")
    body = models.TextField(blank=True, verbose_name="Текст публикации")
    tags = models.CharField(max_length=300, blank=True, verbose_name="Метки")
    artist_name = models.CharField(max_length=120, blank=True, verbose_name="Исполнитель / группа")
    release_year = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="Год выпуска")
    is_published = models.BooleanField(default=True, verbose_name="Показывать в портфолио")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создано")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Изменено")

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = "Публикация портфолио"
        verbose_name_plural = "Публикации портфолио"

    def __str__(self):
        return self.title

    @property
    def tag_list(self):
        return [tag.strip() for tag in self.tags.split(",") if tag.strip()]


class PortfolioPostMedia(models.Model):
    KIND_CHOICES = [("image", "Изображение"), ("video", "Видео"), ("audio", "Аудиозапись")]

    post = models.ForeignKey(PortfolioPost, on_delete=models.CASCADE, related_name="attachments", verbose_name="Публикация")
    file = models.FileField(storage=PortfolioPostStorage(), upload_to="portfolio_posts/", verbose_name="Файл")
    kind = models.CharField(max_length=10, choices=KIND_CHOICES, verbose_name="Тип")
    caption = models.CharField(max_length=180, blank=True, verbose_name="Подпись")
    position = models.PositiveSmallIntegerField(default=0, verbose_name="Порядок")
    track_number = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="Номер трека")
    duration_seconds = models.PositiveIntegerField(null=True, blank=True, verbose_name="Длительность в секундах")

    class Meta:
        ordering = ["position", "pk"]
        verbose_name = "Вложение публикации"
        verbose_name_plural = "Вложения публикаций"

    def __str__(self):
        return self.caption or self.file.name.rsplit("/", 1)[-1]

    @property
    def duration_display(self):
        if self.duration_seconds is None:
            return ""
        hours, remainder = divmod(self.duration_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"


class PortfolioDesignVersion(models.Model):
    profile = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name="design_versions", verbose_name="Профиль")
    label = models.CharField(max_length=120, default="Сохранённая версия", verbose_name="Название версии")
    snapshot = models.JSONField(verbose_name="Настройки оформления")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Сохранено")

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = "Версия оформления"
        verbose_name_plural = "Версии оформления"

    def __str__(self):
        return f"{self.profile} — {self.label}"


class PortfolioReview(models.Model):
    profile = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name="reviews", verbose_name="Портфолио")
    reviewer_name = models.CharField(max_length=80, verbose_name="Преподаватель")
    communication = models.PositiveSmallIntegerField(verbose_name="Подача")
    craft = models.PositiveSmallIntegerField(verbose_name="Качество работ")
    process = models.PositiveSmallIntegerField(verbose_name="Описание процесса")
    completeness = models.PositiveSmallIntegerField(verbose_name="Полнота портфолио")
    comment = models.TextField(max_length=3000, verbose_name="Комментарий")
    is_read = models.BooleanField(default=False, verbose_name="Прочитано студентом")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Дата отзыва")

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = "Отзыв преподавателя"
        verbose_name_plural = "Отзывы преподавателей"

    @property
    def average_score(self):
        return round((self.communication + self.craft + self.process + self.completeness) / 4, 1)

    def __str__(self):
        return f"Отзыв {self.reviewer_name} — {self.profile}"
