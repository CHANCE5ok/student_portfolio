from io import BytesIO
from io import StringIO
import zipfile
from tempfile import TemporaryDirectory
from django.contrib.auth.models import User
from django.http import HttpResponse
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from io import BytesIO
from unittest.mock import patch

from achievements.models import Achievement
from portfolio.models import GuestbookEntry, PortfolioPost, PortfolioPostMedia, StudentProfile
from projects.models import Project, ProjectMedia
from PIL import Image


class PortfolioWorkflowTests(TestCase):
    def test_presentation_guide_is_available_and_links_to_examples(self):
        response = self.client.get(reverse("presentation_guide"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Путеводитель")
        self.assertContains(response, reverse("home") + "#examples")
        self.assertContains(response, "Музыка")

    def test_teacher_demo_command_creates_separate_active_demo_account(self):
        with TemporaryDirectory() as media_root, TemporaryDirectory() as private_root, override_settings(MEDIA_ROOT=media_root, PRIVATE_MEDIA_ROOT=private_root):
            output = StringIO()
            call_command("prepare_teacher_demo", stdout=output)
            account = User.objects.get(username="demo_presenter")
            self.assertTrue(account.is_active)
            self.assertTrue(account.check_password(output.getvalue().split("Пароль: ", 1)[1].splitlines()[0]))
            self.assertTrue(account.student_profile.is_demo)
            self.assertTrue(account.student_profile.is_public)
            self.assertGreater(account.student_profile.projects.count(), 0)
            self.assertGreater(account.student_profile.achievements.count(), 0)
            self.assertGreater(account.student_profile.portfolio_posts.count(), 0)

    def test_home_and_page_editor_show_college_logo_and_creation_tools(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, "/static/images/img.png")
        user = self.create_user("visual_editor")
        self.client.force_login(user)
        response = self.client.get(reverse("page_studio"))
        self.assertContains(response, "id=\"page-paint\"")
        self.assertContains(response, "data-paint-tool=\"pen\"")
        self.assertContains(response, "id=\"add-block\"")
        self.assertContains(response, "id=\"save-status\"")
        self.assertContains(response, "#icon-paint")

    def test_demo_command_creates_varied_public_profiles_and_never_overwrites(self):
        call_command("load_demo_portfolios", stdout=StringIO())
        demos = StudentProfile.objects.filter(is_demo=True, is_public=True)
        self.assertEqual(demos.count(), 3)
        self.assertEqual(demos.values_list("page_theme", flat=True).distinct().count(), 3)
        call_command("load_demo_portfolios", "--refresh-existing", stdout=StringIO())
        self.assertEqual(StudentProfile.objects.get(user__username="demo_mira").page_theme, "emo")
        self.assertEqual(StudentProfile.objects.get(user__username="demo_ilya").page_theme, "pop")
        self.assertEqual(StudentProfile.objects.get(user__username="demo_sonya").page_theme, "cottage")
        mira = demos.get(user__username="demo_mira")
        mira.page_title = "Моё оформление"
        mira.save(update_fields=["page_title"])
        call_command("load_demo_portfolios", stdout=StringIO())
        mira.refresh_from_db()
        self.assertEqual(mira.page_title, "Моё оформление")

    def test_showcase_command_creates_two_public_canvas_profiles(self):
        with TemporaryDirectory() as media_root, TemporaryDirectory() as private_root, override_settings(MEDIA_ROOT=media_root, PRIVATE_MEDIA_ROOT=private_root):
            call_command("load_demo_showcase", stdout=StringIO())
            profiles = list(StudentProfile.objects.filter(user__username__in=["demo_yana", "demo_roma"]).select_related("user"))
            self.assertEqual(len(profiles), 2)
            for profile in profiles:
                self.assertTrue(profile.is_demo)
                self.assertTrue(profile.is_public)
                self.assertTrue(profile.page_art)
                self.assertTrue(profile.page_art.storage.exists(profile.page_art.name))
                self.assertTrue(any(block.get("type") == "canvas" for block in profile.page_blocks))
                response = self.client.get(reverse("public_portfolio", args=[profile.public_id]))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "ЭСКИЗ")
                self.assertNotContains(response, profile.user.username)

    def create_user(self, username, email=None):
        user = User.objects.create_user(username=username, password="TestPass!934", email=email or f"{username}@example.com", first_name="Иван", last_name="Иванов")
        return user

    def test_registration_creates_profile_and_signs_in(self):
        response = self.client.post(reverse("register"), {
            "first_name": "Анна", "last_name": "Тестова", "username": "anna", "email": "anna@example.com",
            "password1": "Long-Test-Password-934!", "password2": "Long-Test-Password-934!",
        })
        self.assertRedirects(response, reverse("dashboard"))
        user = User.objects.get(username="anna")
        self.assertTrue(user.check_password("Long-Test-Password-934!"))
        self.assertTrue(StudentProfile.objects.filter(user=user).exists())
        self.assertTrue(self.client.session.get("_auth_user_id"))

    def test_login_and_post_logout(self):
        self.create_user("student")
        response = self.client.post(reverse("login"), {"username": "student", "password": "TestPass!934"})
        self.assertRedirects(response, reverse("dashboard"))
        response = self.client.post(reverse("logout"))
        self.assertRedirects(response, reverse("login"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_anonymous_dashboard_redirects_to_login(self):
        response = self.client.get(reverse("dashboard"))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('dashboard')}")

    def test_owner_crud_for_project_and_achievement(self):
        user = self.create_user("owner")
        self.client.force_login(user)
        response = self.client.post(reverse("project_create"), {"title": "Учебный проект", "description": "Описание", "technologies": "Django", "project_link": "https://example.com/project"})
        self.assertRedirects(response, reverse("project_list"))
        project = Project.objects.get(student=user.student_profile)
        self.assertContains(self.client.get(reverse("project_list")), "Учебный проект")
        response = self.client.post(reverse("project_update", args=[project.pk]), {"title": "Обновлённый проект", "description": "Текст", "technologies": "Python", "project_link": ""})
        self.assertRedirects(response, reverse("project_list"))
        project.refresh_from_db()
        self.assertEqual(project.title, "Обновлённый проект")
        response = self.client.post(reverse("project_delete", args=[project.pk]))
        self.assertRedirects(response, reverse("project_list"))
        self.assertFalse(Project.objects.filter(pk=project.pk).exists())
        response = self.client.post(reverse("achievement_create"), {"title": "Диплом", "description": "Первое место", "achievement_type": "diploma", "date_received": "2026-05-01"})
        self.assertRedirects(response, reverse("achievement_list"))
        achievement = Achievement.objects.get(student=user.student_profile)
        response = self.client.post(reverse("achievement_update", args=[achievement.pk]), {"title": "Обновлённый диплом", "description": "Обновлено", "achievement_type": "diploma", "date_received": "2026-05-01"})
        self.assertRedirects(response, reverse("achievement_list"))
        achievement.refresh_from_db()
        self.assertEqual(achievement.title, "Обновлённый диплом")
        self.assertContains(self.client.get(reverse("achievement_list")), "Обновлённый диплом")
        response = self.client.post(reverse("achievement_delete", args=[achievement.pk]))
        self.assertRedirects(response, reverse("achievement_list"))
        self.assertFalse(Achievement.objects.filter(pk=achievement.pk).exists())

    def test_user_cannot_read_or_change_another_users_items(self):
        owner = self.create_user("owner")
        outsider = self.create_user("outsider")
        project = Project.objects.create(student=owner.student_profile, title="Чужое", description="Секрет")
        achievement = Achievement.objects.create(student=owner.student_profile, title="Чужой диплом")
        self.client.force_login(outsider)
        self.assertEqual(self.client.get(reverse("project_update", args=[project.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("project_delete", args=[project.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("achievement_update", args=[achievement.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("achievement_delete", args=[achievement.pk])).status_code, 404)
        project.refresh_from_db()
        self.assertEqual(project.title, "Чужое")

    def test_public_portfolio_visibility_and_private_contacts(self):
        user = self.create_user("publicstudent", "private@example.com")
        profile = user.student_profile
        profile.is_public = True
        profile.phone = "+7 900 000-00-00"
        profile.save()
        Project.objects.create(student=profile, title="Открытая работа", description="Описание")
        url = reverse("public_portfolio", args=[profile.public_id])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Открытая работа")
        self.assertContains(response, "Иван Иванов")
        self.assertNotContains(response, "publicstudent")
        self.assertNotContains(response, "private@example.com")
        self.assertNotContains(response, "+7 900 000-00-00")
        profile.is_public = False
        profile.save()
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_achievement_document_requires_owner_or_staff(self):
        owner = self.create_user("docowner")
        outsider = self.create_user("docoutsider")
        item = Achievement.objects.create(student=owner.student_profile, title="Закрытый документ", document="achievements/private.pdf")
        url = reverse("private_achievement_document", args=[item.document.name])
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(outsider)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(owner)
        with patch("django.db.models.fields.files.FieldFile.open", return_value=BytesIO(b"private content")), patch("accounts.views.FileResponse", side_effect=lambda file_handle, **kwargs: HttpResponse(file_handle.read())):
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"private content")

    def test_personal_page_studio_saves_design_and_renders_public_page(self):
        user = self.create_user("designer")
        profile = user.student_profile
        profile.is_public = True
        profile.save()
        self.client.force_login(user)
        response = self.client.get(reverse("page_studio"))
        self.assertEqual(response.status_code, 200)
        png = BytesIO()
        Image.new("RGBA", (12, 12), (169, 38, 52, 255)).save(png, format="PNG")
        upload = SimpleUploadedFile("page-art.png", png.getvalue(), content_type="image/png")
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            response = self.client.post(reverse("page_studio"), {
                "page_title": "Лунная мастерская", "page_tagline": "делаю маленькие вещи",
                "page_status": "собираю сайт", "open_to_internships": "on",
                "contact_email": "folio@example.com", "telegram_url": "https://t.me/sample_student", "github_url": "https://github.com/sample-student",
                "page_theme": "library", "page_accent": "rose",
                "page_custom_accent": "#9E1B32", "page_custom_background": "#F4EFE6",
                "page_custom_accent": "#9E1B32", "page_custom_background": "#F4EFE6",
                "page_layout": "collage", "page_decoration": "stars", "page_art": upload,
                "page_blocks": '[{"type":"note","title":"Моя заметка","content":"<script>alert(1)</script>","url":"","width":"full"},{"type":"link","title":"Мой блог","content":"Ещё мои записи","url":"https://example.com/blog","width":"half"},{"type":"canvas","title":"Мой рисунок","content":"","url":"","width":"full"}]',
            })
            self.assertRedirects(response, reverse("page_studio"))
            profile.refresh_from_db()
            self.assertTrue(profile.page_art)
            self.assertTrue(profile.page_art.storage.exists(profile.page_art.name))
            response = self.client.get(reverse("public_portfolio", args=[profile.public_id]))
            self.assertContains(response, "Лунная мастерская")
            self.assertContains(response, "--paper: #f4efe6")
            self.assertContains(response, "layout-collage")
            self.assertContains(response, "ОТКРЫТ К СТАЖИРОВКАМ")
            self.assertContains(response, "https://example.com/blog")
            self.assertContains(response, "folio@example.com")
            self.assertContains(response, "https://t.me/sample_student")
            self.assertContains(response, "https://github.com/sample-student")
            self.assertNotContains(response, "designer@example.com")
            self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;")
            self.assertNotContains(response, "<script>alert(1)</script>")
            self.assertContains(response, "page-art.png")

    def test_portfolio_posts_attach_gif_and_video_and_owner_can_stream(self):
        owner = self.create_user("postowner")
        gif_buffer = BytesIO()
        Image.new("RGB", (12, 12), (30, 110, 80)).save(gif_buffer, format="GIF")
        gif = SimpleUploadedFile("process.gif", gif_buffer.getvalue(), content_type="image/gif")
        video_bytes = b"\x00\x00\x00\x18ftypisom" + b"test-video-bytes"
        video = SimpleUploadedFile("demo.mp4", video_bytes, content_type="video/mp4")

        with TemporaryDirectory() as media_root, TemporaryDirectory() as private_root, override_settings(MEDIA_ROOT=media_root, PRIVATE_MEDIA_ROOT=private_root):
            self.client.force_login(owner)
            response = self.client.post(reverse("portfolio_post_create"), {
                "title": "Как делалась работа",
                "category": "process",
                "body": "Первый набросок и короткий тест.",
                "is_published": "on",
                "media_files": [gif, video],
            })
            self.assertRedirects(response, reverse("portfolio_post_list"))
            post = PortfolioPost.objects.get(profile=owner.student_profile)
            attachments = list(post.attachments.order_by("kind"))
            self.assertEqual(len(attachments), 2)
            gif_item = next(item for item in attachments if item.kind == "image")
            video_item = next(item for item in attachments if item.kind == "video")
            self.assertTrue(gif_item.file.path.startswith(private_root))
            video_url = reverse("portfolio_post_media", args=[post.pk, video_item.pk])
            response = self.client.get(video_url, HTTP_RANGE="bytes=0-11")
            self.assertEqual(response.status_code, 206)
            self.assertEqual(response["Content-Range"], f"bytes 0-11/{len(video_bytes)}")
            self.assertEqual(b"".join(response.streaming_content), video_bytes[:12])

    def test_private_post_media_is_not_available_to_another_student(self):
        owner = self.create_user("privatepostowner")
        outsider = self.create_user("privatepostoutsider")
        outsider_client = Client()
        outsider_client.force_login(outsider)
        gif_buffer = BytesIO()
        Image.new("RGB", (8, 8), (60, 40, 110)).save(gif_buffer, format="GIF")
        upload = SimpleUploadedFile("private.gif", gif_buffer.getvalue(), content_type="image/gif")
        with TemporaryDirectory() as media_root, TemporaryDirectory() as private_root, override_settings(MEDIA_ROOT=media_root, PRIVATE_MEDIA_ROOT=private_root):
            post = PortfolioPost.objects.create(profile=owner.student_profile, title="Черновая публикация", category="note", is_published=False)
            attachment = PortfolioPostMedia.objects.create(post=post, file=upload, kind="image")
            url = reverse("portfolio_post_media", args=[post.pk, attachment.pk])
            self.assertEqual(outsider_client.get(url).status_code, 404)

    def test_music_album_upload_and_public_audio_player(self):
        owner = self.create_user("musicowner")
        owner.student_profile.is_public = True
        owner.student_profile.save(update_fields=["is_public"])
        audio_bytes = b"ID3\x04\x00\x00\x00\x00\x00\x00demo track data"
        track = SimpleUploadedFile("01-first-track.mp3", audio_bytes, content_type="audio/mpeg")
        track_two = SimpleUploadedFile("02-second-track.mp3", audio_bytes + b" two", content_type="audio/mpeg")
        with TemporaryDirectory() as media_root, TemporaryDirectory() as private_root, override_settings(MEDIA_ROOT=media_root, PRIVATE_MEDIA_ROOT=private_root):
            self.client.force_login(owner)
            response = self.client.post(reverse("portfolio_post_create"), {
                "title": "Первый альбом",
                "category": "music",
                "artist_name": "Домашняя группа",
                "release_year": "2026",
                "body": "Записано дома, все партии мои.",
                "is_published": "on",
                "media_files": [track, track_two],
            })
            self.assertRedirects(response, reverse("portfolio_post_list"))
            post = PortfolioPost.objects.get(profile=owner.student_profile)
            self.assertEqual(post.artist_name, "Домашняя группа")
            self.assertEqual(post.release_year, 2026)
            tracks = list(post.attachments.order_by("position"))
            attachment, second_attachment = tracks
            self.assertEqual(attachment.kind, "audio")
            self.assertEqual(attachment.caption, "01-first-track")
            self.assertEqual((attachment.track_number, second_attachment.track_number), (1, 2))
            metadata_url = reverse("media_library_action", args=["post", attachment.pk, "track"])
            metadata_response = self.client.post(metadata_url, {"track_number": "1", "duration": "3:42"})
            self.assertRedirects(metadata_response, reverse("media_library"))
            attachment.refresh_from_db()
            self.assertEqual(attachment.duration_display, "3:42")
            public_response = Client().get(reverse("public_portfolio", args=[owner.student_profile.public_id]))
            self.assertContains(public_response, "Домашняя группа")
            self.assertContains(public_response, "Первый альбом")
            self.assertContains(public_response, "3:42")
            self.assertContains(public_response, "<audio", html=False)
            media_response = Client().get(reverse("portfolio_post_media", args=[post.pk, attachment.pk]), HTTP_RANGE="bytes=0-5")
            self.assertEqual(media_response.status_code, 206)
            self.assertEqual(b"".join(media_response.streaming_content), audio_bytes[:6])
            archive_response = self.client.get(reverse("export_portfolio"))
            target = self.create_user("music_restore_target")
            self.client.force_login(target)
            backup = SimpleUploadedFile("music-portfolio.zip", archive_response.content, content_type="application/zip")
            restore_response = self.client.post(reverse("backup_restore"), {"confirm_restore": "on", "backup_file": backup})
            self.assertRedirects(restore_response, reverse("dashboard"))
            restored = PortfolioPost.objects.get(profile=target.student_profile, category="music")
            self.assertEqual(restored.artist_name, "Домашняя группа")
            self.assertEqual(restored.release_year, 2026)
            restored_track = restored.attachments.get(track_number=1)
            self.assertEqual(restored_track.kind, "audio")
            self.assertEqual(restored_track.duration_display, "3:42")

    def test_public_portfolio_renders_published_posts_and_hides_drafts(self):
        owner = self.create_user("publishedpostowner")
        profile = owner.student_profile
        profile.is_public = True
        profile.save(update_fields=["is_public"])
        PortfolioPost.objects.create(profile=profile, title="Показанная работа", category="coursework", body="Описание")
        PortfolioPost.objects.create(profile=profile, title="Личный черновик", category="note", is_published=False)
        response = Client().get(reverse("public_portfolio", args=[profile.public_id]))
        self.assertContains(response, "Показанная работа")
        self.assertNotContains(response, "Личный черновик")

    def test_guestbook_messages_require_owner_approval(self):
        owner = self.create_user("wallowner")
        profile = owner.student_profile
        profile.is_public = True
        profile.save()
        url = reverse("public_portfolio", args=[profile.public_id])
        response = self.client.post(url, {"author_name": "Гость", "message": "Привет из интернета!"})
        self.assertRedirects(response, url)
        entry = GuestbookEntry.objects.get(profile=profile)
        self.assertFalse(entry.is_approved)
        self.assertNotContains(self.client.get(url), "Привет из интернета!")
        self.client.force_login(owner)
        response = self.client.post(reverse("guestbook_action", args=[entry.pk, "approve"]))
        self.assertRedirects(response, reverse("page_studio"))
        self.assertContains(self.client.get(url), "Привет из интернета!")

    def test_profile_edit_updates_user_and_skill_selection(self):
        user = self.create_user("editor")
        self.client.force_login(user)
        response = self.client.post(reverse("profile_edit"), {
            "first_name": "Пётр", "last_name": "Сидоров", "email": "editor@example.com",
            "middle_name": "Ильич", "course": "2", "group_name": "ИС-21", "admission_year": "2025",
            "bio": "О себе", "city": "Омск", "phone": "", "is_public": "on",
        })
        self.assertRedirects(response, reverse("dashboard"))
        user.refresh_from_db()
        self.assertEqual(user.first_name, "Пётр")
        self.assertTrue(user.student_profile.is_public)


    def test_portfolio_export_contains_pdf_manifest_and_restore_merges_records(self):
        source = self.create_user("backup_source")
        source.student_profile.bio = "Биография для архива"
        source.student_profile.course = 2
        source.student_profile.save(update_fields=["bio", "course"])
        Project.objects.create(student=source.student_profile, title="Проект из архива", description="Сохранённая работа")
        Achievement.objects.create(student=source.student_profile, title="Достижение из архива", achievement_type="other")
        self.client.force_login(source)
        response = self.client.get(reverse("export_portfolio"))
        self.assertEqual(response.status_code, 200)
        with zipfile.ZipFile(BytesIO(response.content)) as archive:
            self.assertIn("portfolio.pdf", archive.namelist())
            self.assertIn("backup.json", archive.namelist())
            self.assertTrue(archive.read("portfolio.pdf").startswith(b"%PDF-"))
        target = self.create_user("backup_target")
        Project.objects.create(student=target.student_profile, title="Свой проект", description="Не удалять")
        self.client.force_login(target)
        upload = SimpleUploadedFile("portfolio.zip", response.content, content_type="application/zip")
        restored = self.client.post(reverse("backup_restore"), {"confirm_restore": "on", "backup_file": upload})
        self.assertRedirects(restored, reverse("dashboard"))
        target.student_profile.refresh_from_db()
        self.assertEqual(target.student_profile.bio, "Биография для архива")
        self.assertEqual(target.student_profile.course, 2)
        self.assertTrue(Project.objects.filter(student=target.student_profile, title="Проект из архива").exists())
        self.assertTrue(Project.objects.filter(student=target.student_profile, title="Свой проект").exists())
        self.assertTrue(Achievement.objects.filter(student=target.student_profile, title="Достижение из архива").exists())

    def test_teacher_review_secret_link_and_rotation(self):
        owner = self.create_user("review_owner")
        profile = owner.student_profile
        link = reverse("teacher_review", args=[profile.review_token])
        response = Client().post(link, {"reviewer_name": "Преподаватель", "communication": "4", "craft": "5", "process": "3", "completeness": "4", "comment": "Хорошая работа"})
        self.assertRedirects(response, link)
        self.assertEqual(profile.reviews.get().average_score, 4.0)
        self.client.force_login(owner)
        self.assertContains(self.client.get(reverse("dashboard")), "Хорошая работа")
        old_token = profile.review_token
        response = self.client.post(reverse("rotate_review_link"))
        self.assertRedirects(response, reverse("dashboard"))
        profile.refresh_from_db()
        self.assertNotEqual(profile.review_token, old_token)
        self.assertEqual(Client().get(reverse("teacher_review", args=[old_token])).status_code, 404)

    def test_media_library_actions_are_owner_scoped(self):
        owner = self.create_user("media_owner")
        outsider = self.create_user("media_outsider")
        project = Project.objects.create(student=owner.student_profile, title="Галерея", description="Работа")
        media = ProjectMedia.objects.create(project=project, file="project_media/example.png", kind="image", caption="Первый кадр")
        self.client.force_login(outsider)
        url = reverse("media_library_action", args=["project", media.pk, "caption"])
        self.assertEqual(self.client.post(url, {"caption": "Чужая правка"}).status_code, 404)
        self.client.force_login(owner)
        response = self.client.post(url, {"caption": "Обложка проекта"})
        self.assertRedirects(response, reverse("media_library"))
        media.refresh_from_db()
        self.assertEqual(media.caption, "Обложка проекта")
        response = self.client.post(reverse("media_library_action", args=["project", media.pk, "cover"]))
        self.assertRedirects(response, reverse("media_library"))
        self.assertTrue(ProjectMedia.objects.get(pk=media.pk).is_cover)

    def test_design_history_can_restore_only_the_current_students_version(self):
        owner = self.create_user("history_owner")
        other = self.create_user("history_other")
        owner.student_profile.page_title = "Исходная версия"
        owner.student_profile.save(update_fields=["page_title"])
        self.client.force_login(owner)
        response = self.client.post(reverse("page_studio"), {"page_title": "Первая версия", "page_tagline": "делаю маленькие вещи", "page_status": "в работе", "page_theme": "library", "page_accent": "rose", "page_custom_accent": "#9E1B32", "page_custom_background": "#F4EFE6", "page_layout": "collage", "page_decoration": "stars", "page_blocks": '[{"type":"about","title":"Обо мне","content":"","url":"","width":"full"}]'})
        self.assertRedirects(response, reverse("page_studio"))
        owner.student_profile.refresh_from_db()
        self.assertEqual(owner.student_profile.page_title, "Первая версия")
        old = owner.student_profile.design_versions.first()
        self.assertIsNotNone(old)
        foreign = other.student_profile.design_versions.create(label="Чужая версия", snapshot=old.snapshot)
        self.assertEqual(self.client.post(reverse("restore_design_version", args=[foreign.pk])).status_code, 404)
        self.assertContains(self.client.get(reverse("page_studio")), "design-history")
