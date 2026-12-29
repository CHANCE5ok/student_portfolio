import io
import json
import re
import zipfile
from datetime import date, datetime
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageDraw, ImageFont


PAGE_W, PAGE_H = 1240, 1754
MARGIN = 92


def _fonts():
    regular_candidates = [r"C:\Windows\Fonts\arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    bold_candidates = [r"C:\Windows\Fonts\arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
    regular = next((p for p in regular_candidates if Path(p).exists()), None)
    bold = next((p for p in bold_candidates if Path(p).exists()), regular)
    if regular:
        return lambda size: ImageFont.truetype(regular, size), lambda size: ImageFont.truetype(bold, size)
    return lambda size: ImageFont.load_default(size=size), lambda size: ImageFont.load_default(size=size)


def render_portfolio_pdf(profile):
    regular, bold = _fonts()
    pages = []
    image = None
    draw = None
    y = 0

    def new_page():
        nonlocal image, draw, y
        image = Image.new("RGB", (PAGE_W, PAGE_H), "#F4EFE6")
        draw = ImageDraw.Draw(image)
        draw.text((MARGIN, 48), "EKEB  /  ЭЛЕКТРОННОЕ ПОРТФОЛИО", font=regular(19), fill="#756d63")
        draw.line((MARGIN, 88, PAGE_W - MARGIN, 88), fill="#231D1E", width=2)
        y = 120
        pages.append(image)

    def line_height(font):
        return max(28, draw.textbbox((0, 0), "Аq", font=font)[3] + 10)

    def wrap(text, font, width):
        result = []
        for paragraph in str(text or "").splitlines() or [""]:
            words = paragraph.split()
            if not words:
                result.append("")
                continue
            row = ""
            for word in words:
                candidate = f"{row} {word}".strip()
                if draw.textbbox((0, 0), candidate, font=font)[2] <= width or not row:
                    row = candidate
                else:
                    result.append(row)
                    row = word
            result.append(row)
        return result

    def ensure(height):
        nonlocal y
        if y + height > PAGE_H - MARGIN:
            new_page()

    def paragraph(text, font=None, color="#413a35", width=None, gap=8):
        nonlocal y
        font = font or regular(23)
        width = width or PAGE_W - MARGIN * 2
        rows = wrap(text, font, width)
        lh = line_height(font)
        ensure(lh * len(rows) + gap)
        for row in rows:
            draw.text((MARGIN, y), row, font=font, fill=color)
            y += lh
        y += gap

    def heading(text, number=None):
        nonlocal y
        ensure(70)
        y += 22
        if number:
            draw.text((MARGIN, y), number, font=regular(17), fill="#9E1B32")
        draw.text((MARGIN + (52 if number else 0), y - 5), text, font=bold(32), fill="#231D1E")
        y += 50
        draw.line((MARGIN, y, PAGE_W - MARGIN, y), fill="#aa9d8e", width=1)
        y += 18

    def photo(field, max_h=440):
        nonlocal y
        if not field:
            return
        try:
            field.open("rb")
            with Image.open(field) as source:
                source = source.convert("RGB")
                source.thumbnail((PAGE_W - MARGIN * 2, max_h), Image.Resampling.LANCZOS)
                ensure(source.height + 22)
                image.paste(source, (MARGIN, y))
                y += source.height + 16
        except (OSError, ValueError):
            return
        finally:
            field.close()

    new_page()
    full_name = profile.user.get_full_name().strip() or "Студенческое портфолио"
    paragraph(profile.page_tagline or "ПОРТФОЛИО СТУДЕНТА", regular(18), "#8C1830", gap=8)
    paragraph(profile.page_title or full_name, bold(48), "#231D1E", gap=12)
    details = [v for v in [str(profile.specialty) if profile.specialty else "", f"{profile.course} курс" if profile.course else "", profile.group_name, profile.city] if v]
    paragraph("  ·  ".join(details), regular(18), "#756d63")
    photo(profile.photo, 300)
    if profile.bio:
        heading("Обо мне", "01")
        paragraph(profile.bio)
    skills = list(profile.skills.order_by("name").values_list("name", flat=True))
    if skills:
        heading("Навыки", "02")
        paragraph("  ·  ".join(skills), regular(20))

    projects = profile.projects.all().order_by("created_at", "pk")
    if projects.exists():
        heading("Проекты", "03")
        for item in projects:
            paragraph(item.title, bold(25), gap=5)
            cover = item.cover_image
            if cover:
                photo(cover, 360)
            if item.description:
                paragraph(item.description, regular(20))
            if item.technologies:
                paragraph(item.technologies, regular(16), "#756d63", gap=5)
            for media in item.media.all().order_by("position", "pk"):
                if media.kind == "image":
                    photo(media.file, 360)
                else:
                    paragraph(f"Видео: {media.caption or Path(media.file.name).name}", regular(17), "#756d63")

    achievements = profile.achievements.all().order_by("-date_received", "-pk")
    if achievements.exists():
        heading("Достижения", "04")
        for item in achievements:
            paragraph(item.title, bold(23), gap=4)
            meta = " · ".join(v for v in [item.get_achievement_type_display(), item.date_received.strftime("%d.%m.%Y") if item.date_received else ""] if v)
            if meta:
                paragraph(meta, regular(16), "#756d63", gap=5)
            if item.description:
                paragraph(item.description, regular(19))

    posts = profile.portfolio_posts.filter(is_published=True).order_by("created_at", "pk")
    if posts.exists():
        heading("Публикации", "05")
        for post in posts:
            paragraph(post.title, bold(23), gap=4)
            if post.category == "music":
                credits = " · ".join(part for part in [post.artist_name, str(post.release_year) if post.release_year else ""] if part)
                if credits:
                    paragraph(credits, regular(16), "#756d63", gap=5)
            if post.body:
                paragraph(post.body, regular(19))
            for attachment in post.attachments.all().order_by("position", "pk"):
                if attachment.kind == "image":
                    photo(attachment.file, 360)
                elif attachment.kind == "audio":
                    paragraph(f"Аудиозапись: {attachment.caption or Path(attachment.file.name).name}", regular(17), "#756d63")
                else:
                    paragraph(f"Видео: {attachment.caption or Path(attachment.file.name).name}", regular(17), "#756d63")

    for page in pages:
        footer = f"{full_name}  ·  EKEB"
        ImageDraw.Draw(page).text((MARGIN, PAGE_H - 58), footer, font=regular(14), fill="#756d63")
    output = io.BytesIO()
    pages[0].save(output, format="PDF", save_all=True, append_images=pages[1:], resolution=150)
    return output.getvalue()


def create_portfolio_archive(profile):
    media_entries = []
    exported_assets = []
    assets_buffer = io.BytesIO()
    archive_assets = zipfile.ZipFile(assets_buffer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6)
    counter = 0

    def add_asset(field, category):
        nonlocal counter
        if not field:
            return None
        try:
            field.open("rb")
            raw = field.read()
        except (OSError, ValueError):
            return None
        finally:
            field.close()
        counter += 1
        suffix = Path(field.name).suffix.lower()[:12] or ".bin"
        zip_name = f"assets/{category}/{counter:04d}-{uuid4().hex[:8]}{suffix}"
        archive_assets.writestr(zip_name, raw)
        exported_assets.append({"path": zip_name, "original_name": Path(field.name).name, "size": len(raw)})
        return zip_name

    user = profile.user
    data = {
        "format": "ekeb-portfolio-backup-v1",
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "profile": {
            "first_name": user.first_name, "last_name": user.last_name, "email": user.email,
            "middle_name": profile.middle_name, "specialty": profile.specialty.name if profile.specialty else "",
            "course": profile.course, "group_name": profile.group_name, "admission_year": profile.admission_year,
            "bio": profile.bio, "city": profile.city, "phone": profile.phone, "is_public": profile.is_public,
            "page_title": profile.page_title, "page_tagline": profile.page_tagline, "page_status": profile.page_status,
            "open_to_internships": profile.open_to_internships, "contact_email": profile.contact_email,
            "telegram_url": profile.telegram_url, "github_url": profile.github_url,
            "page_theme": profile.page_theme, "page_accent": profile.page_accent,
            "page_custom_accent": profile.page_custom_accent, "page_custom_background": profile.page_custom_background,
            "page_layout": profile.page_layout, "page_decoration": profile.page_decoration,
            "page_blocks": profile.page_blocks,
            "photo_asset": add_asset(profile.photo, "profile"),
            "page_art_asset": add_asset(profile.page_art, "page-art"),
        },
        "skills": list(profile.skills.order_by("name").values_list("name", flat=True)),
        "projects": [], "achievements": [], "posts": [], "assets": exported_assets,
    }
    for project in profile.projects.all().order_by("pk"):
        entry = {"title": project.title, "description": project.description, "technologies": project.technologies, "tags": project.tags, "zin_stamp": project.zin_stamp, "project_link": project.project_link, "image_asset": add_asset(project.image, "project-cover"), "media": []}
        for media in project.media.all().order_by("position", "pk"):
            entry["media"].append({"asset": add_asset(media.file, "project-media"), "kind": media.kind, "caption": media.caption, "position": media.position, "is_cover": media.is_cover})
        data["projects"].append(entry)
    for item in profile.achievements.all().order_by("pk"):
        data["achievements"].append({"title": item.title, "description": item.description, "achievement_type": item.achievement_type, "date_received": item.date_received.isoformat() if item.date_received else None, "document_asset": add_asset(item.document, "achievement-documents")})
    for post in profile.portfolio_posts.all().order_by("pk"):
        entry = {"title": post.title, "category": post.category, "body": post.body, "tags": post.tags, "artist_name": post.artist_name, "release_year": post.release_year, "is_published": post.is_published, "media": []}
        for media in post.attachments.all().order_by("position", "pk"):
            entry["media"].append({"asset": add_asset(media.file, "post-media"), "kind": media.kind, "caption": media.caption, "position": media.position, "track_number": media.track_number, "duration_seconds": media.duration_seconds})
        data["posts"].append(entry)

    # Refresh the manifest's asset list after all related objects have been added.
    data["assets"] = exported_assets
    archive_assets.close()
    pdf = render_portfolio_pdf(profile)
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        archive.writestr("portfolio.pdf", pdf)
        archive.writestr("backup.json", json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"))
        with zipfile.ZipFile(io.BytesIO(assets_buffer.getvalue()), "r") as assets:
            for name in assets.namelist():
                archive.writestr(name, assets.read(name))
        archive.writestr("README.txt", "Архив электронного портфолио EKEB.\\nportfolio.pdf — версия для печати.\\nbackup.json и папка assets — резервная копия для восстановления в этом приложении.\\nАрхив содержит личные данные и документы; храните его в безопасном месте.\\n")
    return output.getvalue()
