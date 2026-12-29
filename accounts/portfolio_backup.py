import io
import json
import zipfile
from datetime import date
from pathlib import PurePosixPath

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.validators import EmailValidator, URLValidator
from django.db import transaction

from achievements.models import Achievement
from portfolio.models import PortfolioPost, PortfolioPostMedia, Skill, Specialty
from projects.models import Project, ProjectMedia
from .forms import PersonalPageForm, validate_image, validate_post_media
from .design_versions import capture_design, save_design_version

MAX_ITEMS = 2500
MAX_UNPACKED = 300 * 1024 * 1024


def _text(value, field, limit, required=False):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ValidationError(f"В архиве некорректное поле «{field}».")
    return value


def _read_archive(upload):
    raw = upload.read()
    if not zipfile.is_zipfile(io.BytesIO(raw)):
        raise ValidationError("Файл не является корректным ZIP-архивом.")
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw), "r")
        infos = archive.infolist()
        if len(infos) > MAX_ITEMS or sum(info.file_size for info in infos) > MAX_UNPACKED:
            raise ValidationError("Архив слишком большой или содержит слишком много файлов.")
        names = [info.filename for info in infos]
        if len(names) != len(set(names)):
            raise ValidationError("В архиве повторяются имена файлов.")
        for name in names:
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts or "\\" in name:
                raise ValidationError("В архиве обнаружен небезопасный путь.")
        manifest_info = archive.getinfo("backup.json")
        if manifest_info.file_size > 10 * 1024 * 1024:
            raise ValidationError("Описание архива слишком большое.")
        data = json.loads(archive.read("backup.json").decode("utf-8"))
    except (KeyError, UnicodeDecodeError, json.JSONDecodeError, zipfile.BadZipFile) as error:
        raise ValidationError("Не удалось прочитать описание резервной копии.") from error
    if not isinstance(data, dict) or data.get("format") != "ekeb-portfolio-backup-v1":
        raise ValidationError("Этот ZIP не является резервной копией EKEB.")
    for key in ("profile", "projects", "achievements", "posts", "skills"):
        if key not in data or (key != "profile" and not isinstance(data[key], list)):
            raise ValidationError("В архиве не хватает разделов портфолио.")
    if not isinstance(data["profile"], dict):
        raise ValidationError("В архиве повреждён профиль.")
    return archive, set(names), data


def _asset(archive, names, path, max_size):
    if path in (None, ""):
        return None
    if not isinstance(path, str) or not path.startswith("assets/") or path not in names:
        raise ValidationError("В архиве отсутствует файл, указанный в описании.")
    info = archive.getinfo(path)
    if info.file_size > max_size:
        raise ValidationError("Один из файлов в архиве превышает допустимый размер.")
    return archive.read(path)


def _check_document(raw, filename):
    suffix = PurePosixPath(filename).suffix.lower()
    if len(raw) > 10 * 1024 * 1024 or suffix not in {".pdf", ".jpg", ".jpeg", ".png"}:
        raise ValidationError("Документ достижения должен быть PDF/JPEG/PNG до 10 МБ.")
    if suffix == ".pdf":
        if not raw.startswith(b"%PDF-"):
            raise ValidationError("Документ PDF повреждён.")
    else:
        upload = SimpleUploadedFile(filename, raw)
        validate_image(upload)


def _media_kind_for_name(filename):
    suffix = PurePosixPath(filename).suffix.lower()
    if suffix in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
        return "image"
    if suffix in {".mp4", ".webm"}:
        return "video"
    if suffix in {".mp3", ".wav", ".ogg", ".m4a", ".flac"}:
        return "audio"
    return None


def _validate_bundle(archive, names, data, profile):
    source = data["profile"]
    for key, maximum in {"first_name": 150, "last_name": 150, "email": 254, "middle_name": 100, "group_name": 50, "bio": 20000, "city": 100, "phone": 20, "page_title": 80, "page_tagline": 180, "page_status": 120, "contact_email": 254, "telegram_url": 200, "github_url": 200}.items():
        _text(source.get(key, ""), key, maximum)
    if source.get("email"):
        EmailValidator()(source["email"])
    if source.get("course") not in (None, "") and (not isinstance(source["course"], int) or isinstance(source["course"], bool) or not 1 <= source["course"] <= 6):
        raise ValidationError("В архиве указан неизвестный курс.")
    if source.get("admission_year") not in (None, ""):
        try:
            if not 2000 <= int(source["admission_year"]) <= date.today().year + 1:
                raise ValueError
        except (TypeError, ValueError):
            raise ValidationError("В архиве указан некорректный год поступления.")
    for boolean_field in ("is_public", "open_to_internships"):
        if boolean_field in source and not isinstance(source[boolean_field], bool):
            raise ValidationError("В архиве повреждены настройки публичности профиля.")
    for key in ("page_theme", "page_layout", "page_accent", "page_decoration"):
        _text(source.get(key, ""), key, 30, required=True)
    page_data = {key: source.get(key, "") for key in PersonalPageForm.Meta.fields if key != "page_art"}
    page_data["page_blocks"] = json.dumps(source.get("page_blocks", []), ensure_ascii=False)
    page_form = PersonalPageForm(page_data, instance=profile)
    if not page_form.is_valid():
        raise ValidationError("Настройки личной страницы в архиве не прошли проверку. Проверь цвета, блоки и адреса ссылок.")
    counts = (len(data["projects"]), len(data["achievements"]), len(data["posts"]), len(data["skills"]))
    if any(count > 300 for count in counts[:3]) or counts[3] > 200:
        raise ValidationError("В архиве слишком много записей.")
    if not all(isinstance(item, dict) for key in ("projects", "achievements", "posts") for item in data[key]):
        raise ValidationError("В архиве повреждена запись проекта, достижения или публикации.")
    for key in ("photo_asset", "page_art_asset"):
        raw = _asset(archive, names, source.get(key), 5 * 1024 * 1024)
        if raw is not None:
            validate_image(SimpleUploadedFile(PurePosixPath(source[key]).name, raw))
    validated = {"profile": page_form.cleaned_data, "assets": {}}

    def read_and_record(path, category, filename=None):
        if not path:
            return None
        limit = 100 * 1024 * 1024 if category == "media" else 10 * 1024 * 1024 if category == "document" else 12 * 1024 * 1024
        raw = _asset(archive, names, path, limit)
        original = filename or PurePosixPath(path).name
        if category == "image":
            validate_image(SimpleUploadedFile(original, raw))
        elif category == "media":
            validated_upload = SimpleUploadedFile(original, raw)
            validate_post_media(validated_upload)
            expected_kind = _media_kind_for_name(original)
            if validated_upload.portfolio_media_kind != expected_kind:
                raise ValidationError("Тип вложения в архиве не совпадает с файлом.")
        elif category == "document":
            _check_document(raw, original)
        validated["assets"][path] = (original, raw)
        return path

    for key in ("photo_asset", "page_art_asset"):
        read_and_record(source.get(key), "image")
    for project in data["projects"]:
        _text(project.get("title"), "project title", 200, required=True)
        _text(project.get("description", ""), "project description", 20000)
        _text(project.get("technologies", ""), "project technologies", 300)
        _text(project.get("tags", ""), "project tags", 300)
        if project.get("zin_stamp", "study") not in {value for value, _ in Project._meta.get_field("zin_stamp").choices}:
            raise ValidationError("В архиве найден неизвестный тип проекта.")
        if project.get("project_link"):
            URLValidator(schemes=["http", "https"])(project["project_link"])
        read_and_record(project.get("image_asset"), "image")
        media_items = project.get("media", [])
        if not isinstance(media_items, list) or len(media_items) > 8:
            raise ValidationError("У проекта в архиве некорректный список файлов.")
        for media in media_items:
            if not isinstance(media, dict) or media.get("kind") not in {"image", "video"}:
                raise ValidationError("В архиве повреждён файл проекта.")
            _text(media.get("caption", ""), "media caption", 180)
            _text(media.get("asset"), "media asset", 300, required=True)
            asset_path = read_and_record(media.get("asset"), "media", media.get("original_name"))
            if asset_path and media["kind"] != _media_kind_for_name(validated["assets"][asset_path][0]):
                raise ValidationError("Тип вложения в архиве не совпадает с файлом.")
    for item in data["achievements"]:
        _text(item.get("title"), "achievement title", 200, required=True)
        _text(item.get("description", ""), "achievement description", 20000)
        if item.get("achievement_type", "other") not in {value for value, _ in Achievement.ACHIEVEMENT_TYPES}:
            raise ValidationError("В архиве найден неизвестный тип достижения.")
        if item.get("date_received"):
            date.fromisoformat(item["date_received"])
        read_and_record(item.get("document_asset"), "document")
    for post in data["posts"]:
        _text(post.get("title"), "post title", 140, required=True)
        _text(post.get("body", ""), "post body", 40000)
        _text(post.get("tags", ""), "post tags", 300)
        _text(post.get("artist_name", ""), "artist name", 120)
        if post.get("release_year") not in (None, "") and (not isinstance(post["release_year"], int) or isinstance(post["release_year"], bool) or not 1900 <= post["release_year"] <= date.today().year + 1):
            raise ValidationError("В архиве указан некорректный год выпуска альбома.")
        if post.get("category", "project") not in {value for value, _ in PortfolioPost.CATEGORY_CHOICES}:
            raise ValidationError("В архиве найдена неизвестная категория публикации.")
        media_items = post.get("media", [])
        if not isinstance(media_items, list) or len(media_items) > 8:
            raise ValidationError("У публикации в архиве некорректный список файлов.")
        for media in media_items:
            if not isinstance(media, dict) or media.get("kind") not in {"image", "video", "audio"}:
                raise ValidationError("В архиве повреждено вложение публикации.")
            _text(media.get("caption", ""), "media caption", 180)
            track_number = media.get("track_number")
            duration_seconds = media.get("duration_seconds")
            if track_number is not None and (not isinstance(track_number, int) or isinstance(track_number, bool) or not 1 <= track_number <= 999):
                raise ValidationError("В архиве указан некорректный номер трека.")
            if duration_seconds is not None and (not isinstance(duration_seconds, int) or isinstance(duration_seconds, bool) or not 1 <= duration_seconds <= 359999):
                raise ValidationError("В архиве указана некорректная длительность трека.")
            if media["kind"] != "audio" and (track_number is not None or duration_seconds is not None):
                raise ValidationError("Данные треклиста указаны для неаудиофайла.")
            _text(media.get("asset"), "media asset", 300, required=True)
            asset_path = read_and_record(media.get("asset"), "media", media.get("original_name"))
            if asset_path and media["kind"] != _media_kind_for_name(validated["assets"][asset_path][0]):
                raise ValidationError("Тип вложения в архиве не совпадает с файлом.")
    if not all(isinstance(skill, str) and 0 < len(skill) <= 100 for skill in data["skills"]):
        raise ValidationError("В архиве обнаружено некорректное название навыка.")
    validated["manifest"] = data
    return validated


def restore_portfolio_archive(upload, profile):
    archive, names, data = _read_archive(upload)
    validated = _validate_bundle(archive, names, data, profile)
    asset_map = validated["assets"]
    source = data["profile"]
    saved_files = []
    counts = {"projects": 0, "achievements": 0, "posts": 0}

    def attach(field, path):
        if not path:
            return
        original, raw = asset_map[path]
        field.save(PurePosixPath(original).name, ContentFile(raw), save=False)
        saved_files.append((field.storage, field.name))

    try:
        with transaction.atomic():
            previous = capture_design(profile)
            specialty_name = source.get("specialty", "").strip()
            profile.specialty = Specialty.objects.get_or_create(name=specialty_name)[0] if specialty_name else None
            for field in ("middle_name", "course", "group_name", "admission_year", "bio", "city", "phone", "is_public", "page_title", "page_tagline", "page_status", "open_to_internships", "contact_email", "telegram_url", "github_url", "page_theme", "page_accent", "page_custom_accent", "page_custom_background", "page_layout", "page_decoration"):
                if field in source:
                    setattr(profile, field, validated["profile"].get(field, source[field]))
            profile.page_blocks = validated["profile"]["page_blocks"]
            if source.get("photo_asset"):
                attach(profile.photo, source["photo_asset"])
            else:
                profile.photo.name = ""
            if source.get("page_art_asset"):
                attach(profile.page_art, source["page_art_asset"])
            else:
                profile.page_art.name = ""
            profile.save()
            if previous != capture_design(profile):
                save_design_version(profile, "Перед восстановлением архива", previous)
            if source.get("first_name") is not None:
                profile.user.first_name = source["first_name"]
                profile.user.last_name = source["last_name"]
                profile.user.email = source["email"]
                profile.user.save(update_fields=["first_name", "last_name", "email"])
            for name in data["skills"]:
                profile.skills.add(Skill.objects.get_or_create(name=name)[0])

            for item in data["projects"]:
                project, created = Project.objects.get_or_create(student=profile, title=item["title"], defaults={key: item.get(key, default) for key, default in (("description", ""), ("technologies", ""), ("tags", ""), ("zin_stamp", "study"), ("project_link", ""))})
                if not created:
                    continue
                attach(project.image, item.get("image_asset"))
                project.save()
                for media in item.get("media", []):
                    file_path = media.get("asset")
                    original, raw = asset_map[file_path]
                    attachment = ProjectMedia(project=project, kind=media["kind"], caption=media.get("caption", ""), position=media.get("position", 0), is_cover=bool(media.get("is_cover")))
                    attach(attachment.file, file_path)
                    attachment.save()
                counts["projects"] += 1

            for item in data["achievements"]:
                achievement, created = Achievement.objects.get_or_create(student=profile, title=item["title"], defaults={"description": item.get("description", ""), "achievement_type": item.get("achievement_type", "other"), "date_received": date.fromisoformat(item["date_received"]) if item.get("date_received") else None})
                if created and item.get("document_asset"):
                    attach(achievement.document, item["document_asset"])
                    achievement.save(update_fields=["document"])
                counts["achievements"] += int(created)

            for item in data["posts"]:
                post, created = PortfolioPost.objects.get_or_create(profile=profile, title=item["title"], defaults={"category": item.get("category", "project"), "body": item.get("body", ""), "tags": item.get("tags", ""), "artist_name": item.get("artist_name", ""), "release_year": item.get("release_year"), "is_published": bool(item.get("is_published", True))})
                if not created:
                    continue
                for media in item.get("media", []):
                    attachment = PortfolioPostMedia(post=post, kind=media["kind"], caption=media.get("caption", ""), position=media.get("position", 0), track_number=media.get("track_number"), duration_seconds=media.get("duration_seconds"))
                    attach(attachment.file, media.get("asset"))
                    attachment.save()
                counts["posts"] += 1
    except Exception:
        for storage, name in saved_files:
            try:
                storage.delete(name)
            except OSError:
                pass
        raise
    return counts
