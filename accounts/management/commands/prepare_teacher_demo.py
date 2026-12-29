from pathlib import Path
import secrets

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management import BaseCommand, CommandError
from django.db import transaction

from achievements.models import Achievement
from portfolio.models import PortfolioPost, PortfolioPostMedia, Skill, Specialty, StudentProfile
from projects.models import Project


USERNAME = "demo_presenter"
ASSET = "polya-illustration.jpg"


class Command(BaseCommand):
    help = "Создаёт отдельный учебный аккаунт с заполненным портфолио для показа преподавателю."

    @transaction.atomic
    def handle(self, *args, **options):
        user = User.objects.filter(username=USERNAME).first()
        created = user is None
        if created:
            user = User(username=USERNAME, email="portfolio.demo@example.com", first_name="Демо", last_name="Студент")
            user.save()
        elif not hasattr(user, "student_profile") or not user.student_profile.is_demo:
            raise CommandError(f"Аккаунт {USERNAME} уже существует и не является демонстрационным; данные не изменены.")

        profile, profile_created = StudentProfile.objects.get_or_create(
            user=user,
            defaults={
                "is_demo": True,
                "is_public": True,
                "specialty": Specialty.objects.get_or_create(name="Информационные системы и программирование")[0],
                "course": 2,
                "group_name": "ИС-21 · пример",
                "admission_year": 2025,
                "bio": "Демонстрационный профиль для показа возможностей электронного портфолио. Все данные учебные и вымышленные.",
                "city": "Учебный пример",
                "page_title": "Мастерская Демо Студента",
                "page_tagline": "учебные работы, заметки о процессе и маленькие эксперименты",
                "page_status": "собираю портфолио",
                "page_theme": "library",
                "page_layout": "collage",
                "contact_email": "portfolio.demo@example.com",
                "open_to_internships": True,
                "page_blocks": [
                    {"type": "about", "title": "ОБО МНЕ", "content": "", "url": "", "width": "full"},
                    {"type": "canvas", "title": "РИСУНОК ИЗ PAINT", "content": "", "url": "", "width": "full"},
                    {"type": "projects", "title": "ПРОЕКТЫ", "content": "", "url": "", "width": "full"},
                    {"type": "achievements", "title": "ДОСТИЖЕНИЯ", "content": "", "url": "", "width": "half"},
                    {"type": "skills", "title": "НАВЫКИ", "content": "", "url": "", "width": "half"},
                    {"type": "posts", "title": "ЗАПИСИ И МЕДИА", "content": "", "url": "", "width": "full"},
                    {"type": "guestbook", "title": "ГОСТЕВАЯ КНИГА", "content": "", "url": "", "width": "full"},
                ],
            },
        )
        if not profile.is_demo and not created:
            raise CommandError("Профиль демо-аккаунта не отмечен как демонстрационный; данные не изменены.")
        profile.is_demo = True
        profile.is_public = True
        if created or profile_created:
            profile.specialty = Specialty.objects.get_or_create(name="Информационные системы и программирование")[0]
            profile.course = 2
            profile.group_name = "ИС-21 · пример"
            profile.admission_year = 2025
            profile.bio = "Демонстрационный профиль для показа возможностей электронного портфолио. Все данные учебные и вымышленные."
            profile.city = "Учебный пример"
            profile.page_title = "Мастерская Демо Студента"
            profile.page_tagline = "учебные работы, заметки о процессе и маленькие эксперименты"
            profile.page_status = "собираю портфолио"
            profile.page_theme = "library"
            profile.page_layout = "collage"
            profile.contact_email = "portfolio.demo@example.com"
            profile.open_to_internships = True
        if not profile.page_blocks:
            profile.page_blocks = [
                {"type": "about", "title": "ОБО МНЕ", "content": "", "url": "", "width": "full"},
                {"type": "canvas", "title": "РИСУНОК ИЗ PAINT", "content": "", "url": "", "width": "full"},
                {"type": "projects", "title": "ПРОЕКТЫ", "content": "", "url": "", "width": "full"},
                {"type": "achievements", "title": "ДОСТИЖЕНИЯ", "content": "", "url": "", "width": "half"},
                {"type": "skills", "title": "НАВЫКИ", "content": "", "url": "", "width": "half"},
                {"type": "posts", "title": "ЗАПИСИ И МЕДИА", "content": "", "url": "", "width": "full"},
                {"type": "guestbook", "title": "ГОСТЕВАЯ КНИГА", "content": "", "url": "", "width": "full"},
            ]
        profile.save()

        profile.skills.set([
            Skill.objects.get_or_create(name=name)[0]
            for name in ("Python", "Вёрстка", "Работа с графикой", "Документация")
        ])
        asset_path = Path(__file__).resolve().parents[3] / "static" / "images" / "demo_gallery" / ASSET
        if asset_path.exists():
            if not profile.photo:
                profile.photo.save(ASSET, ContentFile(asset_path.read_bytes()), save=True)
            project, _ = Project.objects.get_or_create(
                student=profile,
                title="Справочник учебных материалов",
                defaults={
                    "description": "Небольшой учебный прототип: список материалов, поиск и понятные подписи. Этот пример показывает карточку проекта и прикреплённое изображение.",
                    "technologies": "Python · Django · HTML · CSS",
                    "tags": "учебная работа, пример",
                    "zin_stamp": "code",
                },
            )
            if not project.image:
                project.image.save(ASSET, ContentFile(asset_path.read_bytes()), save=True)

            post, _ = PortfolioPost.objects.get_or_create(
                profile=profile,
                title="Как я собирал учебную страницу",
                defaults={
                    "category": "process",
                    "body": "Сначала записал, что должен уметь проект. Потом собрал рабочую версию, проверил формы и добавил иллюстрацию. Здесь можно показать публикации с изображениями, GIF и видео.",
                    "tags": "процесс, пример",
                    "is_published": True,
                },
            )
            if not post.attachments.exists():
                attachment = PortfolioPostMedia(post=post, kind="image", caption="Иллюстрация учебного проекта · пример")
                attachment.file.save(ASSET, ContentFile(asset_path.read_bytes()), save=True)

        Achievement.objects.get_or_create(
            student=profile,
            title="Завершение учебного проекта · пример",
            defaults={
                "description": "Демонстрационная запись для показа списка достижений и формы прикрепления подтверждающего документа.",
                "achievement_type": "other",
            },
        )

        password = secrets.token_urlsafe(12)
        user.set_password(password)
        user.is_active = True
        user.save(update_fields=["password", "is_active"])

        self.stdout.write(self.style.SUCCESS("Демо-аккаунт готов. Пароль показан только сейчас; сохраните его для показа."))
        self.stdout.write(f"Логин: {USERNAME}")
        self.stdout.write(f"Пароль: {password}")
        self.stdout.write(f"Публичное портфолио: /p/{profile.public_id}/")
        self.stdout.write("Это отдельный демонстрационный профиль; обычные аккаунты не менялись.")
