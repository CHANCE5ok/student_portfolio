from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import authenticate, login, logout
from django.utils.http import url_has_allowed_host_and_scheme
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, HttpResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.views.decorators.http import require_http_methods
from django.db import transaction
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.exceptions import ValidationError
from django.urls import reverse
from io import StringIO
import json
import zipfile
import uuid
from django.db.models import Q
from pathlib import Path
import mimetypes
import re

from achievements.models import Achievement
from projects.models import Project, ProjectMedia
from .forms import AchievementForm, BackupRestoreForm, GuestbookForm, PersonalPageForm, PortfolioPostForm, PortfolioReviewForm, PortfolioTrackMetadataForm, ProfileForm, ProjectForm, RegistrationForm, validate_image, validate_post_media
from portfolio.models import GuestbookEntry, PortfolioDesignVersion, PortfolioPost, PortfolioPostMedia, PortfolioReview, StudentProfile
from .design_versions import capture_design, restore_design, save_design_version
from .portfolio_exports import create_portfolio_archive
from .portfolio_backup import restore_portfolio_archive


def home_view(request):
    examples = StudentProfile.objects.filter(is_demo=True, is_public=True).select_related("user", "specialty")
    query = request.GET.get("q", "").strip()[:100]
    theme = request.GET.get("theme", "")
    valid_themes = {value for value, _label in StudentProfile._meta.get_field("page_theme").choices}
    if query:
        examples = examples.filter(
            Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(page_tagline__icontains=query)
            | Q(specialty__name__icontains=query)
        )
    if theme in valid_themes:
        examples = examples.filter(page_theme=theme)
    return render(request, "accounts/home.html", {
        "demo_profiles": examples.order_by("user__last_name"),
        "demo_query": query,
        "demo_theme": theme if theme in valid_themes else "",
        "demo_themes": StudentProfile._meta.get_field("page_theme").choices,
    })


def presentation_guide(request):
    """Simple walkthrough for presenting the app and its main workflows."""
    return render(request, "accounts/presentation_guide.html")


def _filter_options(choices):
    return [{"value": value, "label": label} for value, label in choices]


def register_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = RegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "Регистрация успешно завершена.")
        return redirect("dashboard")
    return render(request, "accounts/register.html", {"form": form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    if request.method == "POST":
        user = authenticate(request, username=request.POST.get("username", "").strip(), password=request.POST.get("password", ""))
        if user:
            login(request, user)
            next_url = request.POST.get("next") or request.GET.get("next", "")
            if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
                return redirect(next_url)
            return redirect("dashboard")
        messages.error(request, "Неверный логин или пароль.")
    return render(request, "accounts/login.html")


@login_required
def dashboard_view(request):
    profile = request.user.student_profile
    profile_tasks = [
        {"label": "Указать имя, специальность и курс", "url": "profile_edit", "done": bool(request.user.first_name and request.user.last_name and profile.specialty and profile.course)},
        {"label": "Добавить изображение профиля", "url": "profile_edit", "done": bool(profile.photo)},
        {"label": "Написать короткий рассказ о себе", "url": "profile_edit", "done": bool(profile.bio.strip())},
        {"label": "Добавить навыки", "url": "profile_edit", "done": profile.skills.exists()},
        {"label": "Добавить хотя бы один проект", "url": "project_create", "done": profile.projects.exists()},
        {"label": "Добавить достижение", "url": "achievement_create", "done": profile.achievements.exists()},
        {"label": "Настроить заголовок и разделы страницы", "url": "page_studio", "done": bool(profile.page_title.strip() and profile.page_blocks)},
        {"label": "Сделать портфолио публичным", "url": "profile_edit", "done": profile.is_public},
    ]
    completed_tasks = sum(task["done"] for task in profile_tasks)
    return render(request, "accounts/dashboard.html", {
        "profile": profile,
        "achievements_count": profile.achievements.count(),
        "projects_count": profile.projects.count(),
        "posts_count": profile.portfolio_posts.count(),
        "skills_count": profile.skills.count(),
        "profile_tasks": profile_tasks,
        "profile_completion": round(completed_tasks * 100 / len(profile_tasks)),
        "profile_tasks_remaining": len(profile_tasks) - completed_tasks,
        "recent_reviews": request.user.student_profile.reviews.all()[:5],
        "unread_reviews_count": request.user.student_profile.reviews.filter(is_read=False).count(),
        "review_url": request.build_absolute_uri(reverse("teacher_review", args=[request.user.student_profile.review_token])),
    })


@login_required
def logout_view(request):
    if request.method == "POST":
        logout(request)
        messages.success(request, "Вы успешно вышли из аккаунта.")
        return redirect("login")
    return redirect("dashboard")


@login_required
def profile_edit(request):
    profile = request.user.student_profile
    form = ProfileForm(request.POST or None, request.FILES or None, instance=profile, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Профиль сохранён.")
        return redirect("dashboard")
    return render(request, "accounts/form.html", {"form": form, "title": "Редактирование профиля", "submit_label": "Сохранить профиль"})


@login_required
def achievement_list(request):
    items = Achievement.objects.filter(student=request.user.student_profile)
    query = request.GET.get("q", "").strip()[:100]
    category = request.GET.get("type", "")
    sort_order = request.GET.get("sort", "newest")
    valid_categories = {value for value, _label in Achievement.ACHIEVEMENT_TYPES}
    if query:
        items = items.filter(Q(title__icontains=query) | Q(description__icontains=query))
    if category in valid_categories:
        items = items.filter(achievement_type=category)
    if sort_order not in {"newest", "oldest", "title"}:
        sort_order = "newest"
    ordering = {"newest": "-created_at", "oldest": "created_at", "title": "title"}[sort_order]
    return render(request, "accounts/item_list.html", {
        "items": items.order_by(ordering, "pk"), "title": "Мои достижения", "add_url": "achievement_create", "kind": "achievement",
        "query": query, "active_filter": category if category in valid_categories else "",
        "filter_param": "type", "filter_label": "Тип достижения", "filter_options": _filter_options(Achievement.ACHIEVEMENT_TYPES),
        "search_label": "Поиск по названию и описанию",
        "sort_order": sort_order,
    })


@login_required
def achievement_create(request):
    return achievement_edit(request)


@login_required
def achievement_update(request, pk):
    item = get_object_or_404(Achievement, pk=pk, student=request.user.student_profile)
    return achievement_edit(request, item)


def achievement_edit(request, item=None):
    form = AchievementForm(request.POST or None, request.FILES or None, instance=item)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.student = request.user.student_profile
        obj.save()
        messages.success(request, "Достижение сохранено.")
        return redirect("achievement_list")
    return render(request, "accounts/form.html", {"form": form, "title": "Изменить достижение" if item else "Новое достижение", "submit_label": "Сохранить"})


@login_required
def achievement_delete(request, pk):
    item = get_object_or_404(Achievement, pk=pk, student=request.user.student_profile)
    if request.method == "POST":
        item.delete()
        messages.success(request, "Достижение удалено.")
        return redirect("achievement_list")
    return render(request, "accounts/confirm_delete.html", {"item": item, "title": "Удалить достижение?", "cancel_url": "achievement_list"})


@login_required
def project_list(request):
    items = Project.objects.filter(student=request.user.student_profile)
    query = request.GET.get("q", "").strip()[:100]
    category = request.GET.get("stamp", "")
    sort_order = request.GET.get("sort", "newest")
    choices = Project._meta.get_field("zin_stamp").choices
    valid_categories = {value for value, _label in choices}
    if query:
        items = items.filter(Q(title__icontains=query) | Q(description__icontains=query) | Q(technologies__icontains=query) | Q(tags__icontains=query))
    if category in valid_categories:
        items = items.filter(zin_stamp=category)
    if sort_order not in {"newest", "oldest", "title"}:
        sort_order = "newest"
    ordering = {"newest": "-created_at", "oldest": "created_at", "title": "title"}[sort_order]
    return render(request, "accounts/item_list.html", {
        "items": items.order_by(ordering, "pk"), "title": "Мои проекты", "add_url": "project_create", "kind": "project",
        "query": query, "active_filter": category if category in valid_categories else "",
        "filter_param": "stamp", "filter_label": "Тип работы", "filter_options": _filter_options(choices),
        "search_label": "Поиск по названию, описанию и меткам",
        "sort_order": sort_order,
    })


@login_required
def project_create(request):
    return project_edit(request)


@login_required
def project_update(request, pk):
    item = get_object_or_404(Project, pk=pk, student=request.user.student_profile)
    return project_edit(request, item)


def _save_project_media(project, uploads):
    position = project.media.count()
    has_image_cover = project.media.filter(is_cover=True, kind="image").exists() or bool(project.image)
    for offset, upload in enumerate(uploads):
        item = ProjectMedia(
            project=project,
            kind=upload.portfolio_media_kind,
            caption=Path(upload.name).stem[:180],
            position=position + offset,
            is_cover=(upload.portfolio_media_kind == "image" and not has_image_cover),
        )
        item.file.save(upload.name, upload, save=True)
        if item.is_cover:
            has_image_cover = True


def project_edit(request, item=None):
    form = ProjectForm(request.POST or None, request.FILES or None, instance=item)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            obj = form.save(commit=False)
            obj.student = request.user.student_profile
            obj.save()
            _save_project_media(obj, form.cleaned_data.get("media_files", []))
        messages.success(request, "Проект сохранён.")
        return redirect("project_list")
    return render(request, "accounts/form.html", {"form": form, "title": "Изменить проект" if item else "Новый проект", "submit_label": "Сохранить"})


@login_required
def project_delete(request, pk):
    item = get_object_or_404(Project, pk=pk, student=request.user.student_profile)
    if request.method == "POST":
        item.delete()
        messages.success(request, "Проект удалён.")
        return redirect("project_list")
    return render(request, "accounts/confirm_delete.html", {"item": item, "title": "Удалить проект?", "cancel_url": "project_list"})


@login_required
def media_library(request):
    profile = request.user.student_profile
    projects = profile.projects.prefetch_related("media").order_by("title")
    posts = profile.portfolio_posts.prefetch_related("attachments").order_by("title")
    return render(request, "accounts/media_library.html", {"projects": projects, "posts": posts})


@login_required
@require_POST
def media_library_action(request, kind, pk, action):
    if kind == "project":
        item = get_object_or_404(ProjectMedia.objects.select_related("project"), pk=pk, project__student=request.user.student_profile)
        siblings = ProjectMedia.objects.filter(project=item.project)
        back = "media_library"
        if action == "cover":
            if item.kind != "image":
                raise Http404
            siblings.update(is_cover=False)
            item.is_cover = True
            item.save(update_fields=["is_cover"])
            messages.success(request, "Обложка проекта обновлена.")
        elif action == "delete":
            item.file.delete(save=False)
            item.delete()
            messages.success(request, "Файл проекта удалён.")
        elif action == "caption":
            item.caption = request.POST.get("caption", "").strip()[:180]
            item.save(update_fields=["caption"])
            messages.success(request, "Подпись сохранена.")
        elif action in {"up", "down"}:
            ordered = list(siblings.order_by("position", "pk"))
            index = ordered.index(item)
            other_index = index + (-1 if action == "up" else 1)
            if 0 <= other_index < len(ordered):
                ordered[index].position, ordered[other_index].position = ordered[other_index].position, ordered[index].position
                ordered[index].save(update_fields=["position"])
                ordered[other_index].save(update_fields=["position"])
        else:
            raise Http404
    elif kind == "post":
        item = get_object_or_404(PortfolioPostMedia.objects.select_related("post"), pk=pk, post__profile=request.user.student_profile)
        siblings = PortfolioPostMedia.objects.filter(post=item.post)
        if action == "delete":
            item.file.delete(save=False)
            item.delete()
            if item.kind == "audio":
                for track_number, track in enumerate(siblings.filter(kind="audio").order_by("position", "pk"), start=1):
                    if track.track_number != track_number:
                        track.track_number = track_number
                        track.save(update_fields=["track_number"])
            messages.success(request, "Вложение публикации удалено.")
        elif action == "caption":
            item.caption = request.POST.get("caption", "").strip()[:180]
            item.save(update_fields=["caption"])
            messages.success(request, "Подпись сохранена.")
        elif action == "track" and item.kind == "audio":
            form = PortfolioTrackMetadataForm(request.POST)
            if form.is_valid():
                duplicate = siblings.filter(kind="audio", track_number=form.cleaned_data["track_number"]).exclude(pk=item.pk).exists()
                if duplicate:
                    messages.error(request, "Такой номер уже занят другим треком этого альбома.")
                else:
                    item.track_number = form.cleaned_data["track_number"]
                    item.duration_seconds = form.duration_seconds
                    item.save(update_fields=["track_number", "duration_seconds"])
                    messages.success(request, "Номер и длительность трека сохранены.")
            else:
                messages.error(request, "Не удалось сохранить трек: " + " ".join(error for errors in form.errors.values() for error in errors))
        elif action in {"up", "down"}:
            ordered = list(siblings.order_by("position", "pk"))
            index = ordered.index(item)
            other_index = index + (-1 if action == "up" else 1)
            if 0 <= other_index < len(ordered):
                ordered[index].position, ordered[other_index].position = ordered[other_index].position, ordered[index].position
                ordered[index].save(update_fields=["position"])
                ordered[other_index].save(update_fields=["position"])
                audio_tracks = [media for media in ordered if media.kind == "audio"]
                for track_number, track in enumerate(audio_tracks, start=1):
                    if track.track_number != track_number:
                        track.track_number = track_number
                        track.save(update_fields=["track_number"])
        else:
            raise Http404
    else:
        raise Http404
    return redirect("media_library")


def project_media_file(request, pk, media_pk):
    item = get_object_or_404(ProjectMedia.objects.select_related("project__student"), pk=media_pk, project_id=pk)
    profile = item.project.student
    owner_or_staff = request.user.is_authenticated and (request.user.is_staff or profile.user_id == request.user.pk)
    if not owner_or_staff and not profile.is_public:
        raise Http404
    try:
        handle = item.file.open("rb")
    except (FileNotFoundError, OSError):
        raise Http404("Медиафайл не найден.")
    content_type = mimetypes.guess_type(item.file.name)[0] or "application/octet-stream"
    response = FileResponse(handle, content_type=content_type, as_attachment=False, filename=Path(item.file.name).name)
    response["X-Content-Type-Options"] = "nosniff"
    return response


@login_required
def portfolio_post_list(request):
    posts = PortfolioPost.objects.filter(profile=request.user.student_profile).prefetch_related("attachments")
    query = request.GET.get("q", "").strip()[:100]
    category = request.GET.get("category", "")
    state = request.GET.get("state", "all")
    sort_order = request.GET.get("sort", "newest")
    valid_categories = {value for value, _label in PortfolioPost.CATEGORY_CHOICES}
    if query:
        posts = posts.filter(Q(title__icontains=query) | Q(body__icontains=query) | Q(tags__icontains=query))
    if category in valid_categories:
        posts = posts.filter(category=category)
    if state == "published":
        posts = posts.filter(is_published=True)
    elif state == "draft":
        posts = posts.filter(is_published=False)
    else:
        state = "all"
    if sort_order not in {"newest", "oldest", "title"}:
        sort_order = "newest"
    ordering = {"newest": "-created_at", "oldest": "created_at", "title": "title"}[sort_order]
    return render(request, "accounts/post_list.html", {
        "posts": posts.order_by(ordering, "pk"), "query": query, "active_category": category if category in valid_categories else "",
        "post_categories": _filter_options(PortfolioPost.CATEGORY_CHOICES), "post_state": state,
        "sort_order": sort_order,
    })


def _save_post_attachments(post, uploads):
    start_position = post.attachments.count()
    next_track_number = post.attachments.filter(kind="audio").order_by("-track_number").values_list("track_number", flat=True).first() or 0
    next_track_number += 1
    for position, upload in enumerate(uploads, start=start_position):
        is_audio = upload.portfolio_media_kind == "audio"
        PortfolioPostMedia.objects.create(
            post=post,
            file=upload,
            kind=upload.portfolio_media_kind,
            caption=Path(upload.name).stem[:180],
            position=position,
            track_number=next_track_number if is_audio else None,
        )
        if is_audio:
            next_track_number += 1


@login_required
def portfolio_post_create(request):
    form = PortfolioPostForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            post = form.save(commit=False)
            post.profile = request.user.student_profile
            post.save()
            _save_post_attachments(post, form.cleaned_data["media_files"])
        messages.success(request, "Публикация добавлена в портфолио.")
        return redirect("portfolio_post_list")
    return render(request, "accounts/post_form.html", {"form": form, "title": "Новая публикация", "post": None})


@login_required
def portfolio_post_update(request, pk):
    post = get_object_or_404(PortfolioPost, pk=pk, profile=request.user.student_profile)
    form = PortfolioPostForm(request.POST or None, request.FILES or None, instance=post)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            form.save()
            _save_post_attachments(post, form.cleaned_data["media_files"])
        messages.success(request, "Публикация обновлена.")
        return redirect("portfolio_post_list")
    return render(request, "accounts/post_form.html", {"form": form, "title": "Изменить публикацию", "post": post})


@login_required
def portfolio_post_delete(request, pk):
    post = get_object_or_404(PortfolioPost.objects.prefetch_related("attachments"), pk=pk, profile=request.user.student_profile)
    if request.method == "POST":
        for attachment in post.attachments.all():
            attachment.file.delete(save=False)
        post.delete()
        messages.success(request, "Публикация удалена.")
        return redirect("portfolio_post_list")
    return render(request, "accounts/confirm_delete.html", {"item": post, "title": "Удалить публикацию?", "cancel_url": "portfolio_post_list"})


@login_required
@require_POST
def portfolio_post_media_delete(request, pk, media_pk):
    post = get_object_or_404(PortfolioPost, pk=pk, profile=request.user.student_profile)
    attachment = get_object_or_404(PortfolioPostMedia, pk=media_pk, post=post)
    attachment.file.delete(save=False)
    attachment.delete()
    messages.success(request, "Вложение удалено.")
    return redirect("portfolio_post_update", pk=post.pk)


def portfolio_post_media(request, pk, media_pk):
    attachment = get_object_or_404(
        PortfolioPostMedia.objects.select_related("post__profile__user"),
        pk=media_pk,
        post_id=pk,
    )
    post = attachment.post
    owner_or_staff = request.user.is_authenticated and (request.user.is_staff or post.profile.user_id == request.user.pk)
    if not owner_or_staff and not (post.profile.is_public and post.is_published):
        raise Http404
    try:
        file_handle = attachment.file.open("rb")
    except (FileNotFoundError, OSError):
        raise Http404("Медиафайл не найден.")

    content_type = mimetypes.guess_type(attachment.file.name)[0] or "application/octet-stream"
    file_size = attachment.file.size
    range_header = request.headers.get("Range", "")
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header)
    if attachment.kind in {"video", "audio"} and match:
        first, last = match.groups()
        if first:
            start = int(first)
            end = min(int(last) if last else file_size - 1, file_size - 1)
        else:
            suffix = int(last or 0)
            start, end = max(file_size - suffix, 0), file_size - 1
        if start >= file_size or end < start:
            file_handle.close()
            response = HttpResponse(status=416)
            response["Content-Range"] = f"bytes */{file_size}"
            return response
        file_handle.seek(start)
        remaining = end - start + 1

        def stream_range():
            nonlocal remaining
            try:
                while remaining:
                    chunk = file_handle.read(min(64 * 1024, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                    yield chunk
            finally:
                file_handle.close()

        response = StreamingHttpResponse(stream_range(), status=206, content_type=content_type)
        response["Content-Range"] = f"bytes {start}-{end}/{file_size}"
        response["Content-Length"] = str(end - start + 1)
        response["Accept-Ranges"] = "bytes"
        response["Content-Disposition"] = "inline"
        return response

    response = FileResponse(file_handle, content_type=content_type, as_attachment=False)
    response["Accept-Ranges"] = "bytes"
    response["Content-Disposition"] = "inline"
    return response


def public_portfolio(request, public_id):
    profile = get_object_or_404(StudentProfile.objects.select_related("user", "specialty").prefetch_related("skills", "achievements", "projects__media", "portfolio_posts__attachments"), public_id=public_id, is_public=True)
    form = GuestbookForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        entry = form.save(commit=False)
        entry.profile = profile
        entry.save()
        messages.success(request, "Запись отправлена владельцу на одобрение.")
        return redirect("public_portfolio", public_id=profile.public_id)
    theme_classes = {"paper": "theme-paper", "library": "theme-library", "garden": "theme-garden", "risograph": "theme-risograph", "emo": "theme-emo", "pop": "theme-pop", "cottage": "theme-cottage"}
    layout_classes = {"sidebar": "layout-sidebar", "stack": "layout-stack", "collage": "layout-collage"}
    decorations = {"sparkles": "✧", "flowers": "✿", "hearts": "♡", "stars": "★", "none": ""}
    page_accent = profile.page_custom_accent if re.fullmatch(r"#[0-9a-fA-F]{6}", profile.page_custom_accent or "") else "#9E1B32"
    page_background = profile.page_custom_background if re.fullmatch(r"#[0-9a-fA-F]{6}", profile.page_custom_background or "") else "#F4EFE6"
    if profile.page_theme == "emo" and page_background.lower() == "#f4efe6":
        page_background = "#211d22"
    context = {
        "profile": profile,
        "theme_class": theme_classes.get(profile.page_theme, "theme-paper"),
        "accent_class": "accent-custom",
        "layout_class": layout_classes.get(profile.page_layout, "layout-sidebar"),
        "decoration": decorations.get(profile.page_decoration, "✧"),
        "guestbook_form": form,
        "guestbook_entries": profile.guestbook_entries.filter(is_approved=True)[:30],
        "page_blocks": profile.page_blocks or PersonalPageForm.DEFAULT_BLOCKS,
        "portfolio_posts": profile.portfolio_posts.filter(is_published=True),
        "custom_style": "--accent: {}; --paper: {};".format(
            "#9E1B32" if page_accent.lower() == "#ad2838" else page_accent,
            "#F4EFE6" if page_background.lower() == "#fffdfa" else page_background,
        ),
    }
    return render(request, "accounts/public_portfolio.html", context)


@login_required
def page_studio(request):
    profile = request.user.student_profile
    form = PersonalPageForm(request.POST or None, request.FILES or None, instance=profile)
    if request.method == "POST" and form.is_valid():
        previous = capture_design(profile)
        form.save()
        if form.has_changed():
            from django.utils import timezone
            save_design_version(profile, f"До сохранения · {timezone.localtime().strftime('%d.%m.%Y %H:%M')}", previous)
        messages.success(request, "Дизайн личной страницы сохранён.")
        return redirect("page_studio")
    context = {
        "form": form,
        "profile": profile,
        "design_versions": profile.design_versions.all()[:15],
        "pending_entries": profile.guestbook_entries.filter(is_approved=False),
        "approved_entries": profile.guestbook_entries.filter(is_approved=True),
        "title": "Студия личной страницы",
        "submit_label": "Сохранить дизайн",
    }
    return render(request, "accounts/page_studio.html", context)


@login_required
@require_POST
def restore_design_version(request, pk):
    profile = request.user.student_profile
    version = get_object_or_404(PortfolioDesignVersion, pk=pk, profile=profile)
    current = capture_design(profile)
    if current != version.snapshot:
        save_design_version(profile, "Перед восстановлением", current)
    restore_design(profile, version.snapshot)
    messages.success(request, f"Восстановлена версия «{version.label}».")
    return redirect("page_studio")


@login_required
def export_portfolio(request):
    payload = create_portfolio_archive(request.user.student_profile)
    response = HttpResponse(payload, content_type="application/zip")
    response["Content-Disposition"] = 'attachment; filename="ekeb-portfolio-backup.zip"'
    response["X-Content-Type-Options"] = "nosniff"
    return response


@login_required
def backup_restore(request):
    form = BackupRestoreForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            counts = restore_portfolio_archive(form.cleaned_data["backup_file"], request.user.student_profile)
        except (ValidationError, ValueError, zipfile.BadZipFile, json.JSONDecodeError) as error:
            form.add_error("backup_file", str(error))
        else:
            messages.success(request, f"Архив восстановлен: добавлено проектов — {counts['projects']}, достижений — {counts['achievements']}, публикаций — {counts['posts']}. Старые записи с другими названиями сохранены.")
            return redirect("dashboard")
    return render(request, "accounts/backup_restore.html", {"form": form})


@login_required
@require_POST
def mark_review_read(request, pk):
    review = get_object_or_404(PortfolioReview, pk=pk, profile=request.user.student_profile)
    review.is_read = True
    review.save(update_fields=["is_read"])
    return redirect("dashboard")


@login_required
@require_POST
def rotate_review_link(request):
    profile = request.user.student_profile
    profile.review_token = uuid.uuid4()
    profile.save(update_fields=["review_token", "updated_at"])
    messages.success(request, "Создана новая закрытая ссылка. Предыдущая ссылка больше не работает.")
    return redirect("dashboard")


def teacher_review(request, token):
    profile = get_object_or_404(StudentProfile.objects.select_related("user", "specialty"), review_token=token)
    form = PortfolioReviewForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        review = form.save(commit=False)
        review.profile = profile
        review.save()
        messages.success(request, "Отзыв сохранён. Студент увидит его в личном кабинете.")
        return redirect("teacher_review", token=profile.review_token)
    return render(request, "accounts/teacher_review.html", {
        "profile": profile,
        "projects": profile.projects.order_by("-created_at")[:8],
        "achievements": profile.achievements.order_by("-created_at")[:8],
        "form": form,
    })


@staff_member_required
@require_http_methods(["GET", "POST"])
def demo_showcase_manage(request):
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "toggle":
            profile = get_object_or_404(StudentProfile, pk=request.POST.get("profile_id"), is_demo=True)
            profile.is_public = not profile.is_public
            profile.save(update_fields=["is_public", "updated_at"])
            messages.success(request, f"Пример «{profile.user.get_full_name()}» {'показан' if profile.is_public else 'скрыт'}.")
        elif action == "restore":
            call_command("load_demo_showcase", reset_demo=True, stdout=StringIO())
            messages.success(request, "Демонстрационные профили восстановлены.")
        else:
            raise Http404
        return redirect("demo_showcase_manage")
    profiles = StudentProfile.objects.filter(is_demo=True).select_related("user", "specialty").order_by("user__last_name")
    return render(request, "accounts/demo_showcase_manage.html", {"profiles": profiles})


@login_required
@require_POST
def guestbook_action(request, pk, action):
    entry = get_object_or_404(GuestbookEntry, pk=pk, profile=request.user.student_profile)
    if action == "approve":
        entry.is_approved = True
        entry.save(update_fields=["is_approved"])
        messages.success(request, "Запись опубликована.")
    elif action == "delete":
        entry.delete()
        messages.success(request, "Запись удалена.")
    else:
        raise Http404
    return redirect("page_studio")


@login_required
def private_achievement_document(request, document_name):
    item = get_object_or_404(Achievement, document=document_name)
    if not request.user.is_staff and item.student.user_id != request.user.pk:
        raise Http404
    try:
        file_handle = item.document.open("rb")
    except (FileNotFoundError, OSError):
        raise Http404("Документ не найден.")
    return FileResponse(file_handle, as_attachment=True, filename=item.document.name.rsplit("/", 1)[-1])
