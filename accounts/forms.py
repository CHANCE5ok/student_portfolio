from pathlib import Path
from datetime import date
import json
import re

from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from PIL import Image, UnidentifiedImageError

from achievements.models import Achievement
from portfolio.models import GuestbookEntry, PortfolioPost, Skill, Specialty, StudentProfile
from projects.models import Project


def validate_image(upload):
    if not upload:
        return upload
    if upload.size > 5 * 1024 * 1024:
        raise ValidationError("Изображение должно быть не больше 5 МБ.")
    try:
        image = Image.open(upload)
        if image.format not in {"JPEG", "PNG", "WEBP", "GIF"}:
            raise ValidationError("Разрешены изображения JPEG, PNG, WEBP или GIF.")
        image.verify()
        upload.seek(0)
    except (UnidentifiedImageError, OSError):
        raise ValidationError("Файл не является корректным изображением.")
    return upload


def validate_post_media(upload):
    if not upload:
        return upload
    extension = Path(upload.name).suffix.lower()
    image_formats = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP", ".gif": "GIF"}
    video_extensions = {".mp4", ".webm"}
    if extension in image_formats:
        if upload.size > 12 * 1024 * 1024:
            raise ValidationError("Фото или GIF должен быть не больше 12 МБ.")
        try:
            image = Image.open(upload)
            if image.format != image_formats[extension]:
                raise ValidationError("Тип файла не совпадает с содержимым изображения.")
            if image.width * image.height > 40_000_000:
                raise ValidationError("Размер изображения слишком большой.")
            image.verify()
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
            raise ValidationError("Файл повреждён или не является корректным изображением.")
        finally:
            upload.seek(0)
        upload.portfolio_media_kind = "image"
        return upload
    if extension in video_extensions:
        if upload.size > 100 * 1024 * 1024:
            raise ValidationError("Видео должно быть не больше 100 МБ.")
        header = upload.read(16)
        upload.seek(0)
        is_mp4 = extension == ".mp4" and len(header) >= 12 and header[4:8] == b"ftyp"
        is_webm = extension == ".webm" and header.startswith(b"\x1a\x45\xdf\xa3")
        if not (is_mp4 or is_webm):
            raise ValidationError("Разрешены корректные видео MP4 или WebM.")
        upload.portfolio_media_kind = "video"
        return upload
    audio_extensions = {".mp3", ".wav", ".ogg", ".m4a", ".flac"}
    if extension in audio_extensions:
        if upload.size > 50 * 1024 * 1024:
            raise ValidationError("Аудиофайл не должен быть больше 50 МБ.")
        header = upload.read(16)
        upload.seek(0)
        is_mp3 = extension == ".mp3" and (header.startswith(b"ID3") or (len(header) >= 2 and header[0] == 0xFF and header[1] & 0xE0 == 0xE0))
        is_wav = extension == ".wav" and len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WAVE"
        is_ogg = extension == ".ogg" and header.startswith(b"OggS")
        is_m4a = extension == ".m4a" and len(header) >= 12 and header[4:8] == b"ftyp"
        is_flac = extension == ".flac" and header.startswith(b"fLaC")
        if not any((is_mp3, is_wav, is_ogg, is_m4a, is_flac)):
            raise ValidationError("Файл не похож на корректную аудиозапись выбранного формата.")
        upload.portfolio_media_kind = "audio"
        return upload
    raise ValidationError("Прикрепляй фото JPEG/PNG/WEBP/GIF, видео MP4/WebM или аудио MP3/WAV/OGG/M4A/FLAC.")


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    widget = MultipleFileInput

    def clean(self, data, initial=None):
        if data in (None, ""):
            return []
        files = data if isinstance(data, (list, tuple)) else [data]
        return [super(MultipleFileField, self).clean(upload, initial) for upload in files]


class RegistrationForm(forms.ModelForm):
    password1 = forms.CharField(label="Пароль", widget=forms.PasswordInput)
    password2 = forms.CharField(label="Повторите пароль", widget=forms.PasswordInput)
    specialty = forms.ModelChoiceField(queryset=Specialty.objects.filter(is_active=True), required=False, label="Специальность")
    course = forms.ChoiceField(choices=[("", "Выберите курс")] + [(str(n), f"{n} курс") for n in range(1, 7)], required=False, label="Курс")
    group_name = forms.CharField(max_length=50, required=False, label="Группа")

    class Meta:
        model = User
        fields = ["first_name", "last_name", "username", "email"]
        labels = {"first_name": "Имя", "last_name": "Фамилия", "username": "Логин", "email": "Электронная почта"}

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Пользователь с такой почтой уже существует.")
        return email

    def clean_password1(self):
        password = self.cleaned_data["password1"]
        validate_password(password)
        return password

    def clean(self):
        data = super().clean()
        if data.get("password1") and data.get("password2") and data["password1"] != data["password2"]:
            self.add_error("password2", "Пароли не совпадают.")
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
            profile = user.student_profile
            profile.specialty = self.cleaned_data.get("specialty")
            course = self.cleaned_data.get("course")
            profile.course = int(course) if course else None
            profile.group_name = self.cleaned_data.get("group_name", "")
            profile.save()
        return user


class ProfileForm(forms.ModelForm):
    first_name = forms.CharField(label="Имя", max_length=150)
    last_name = forms.CharField(label="Фамилия", max_length=150)
    email = forms.EmailField(label="Электронная почта")

    class Meta:
        model = StudentProfile
        fields = ["middle_name", "photo", "specialty", "course", "group_name", "admission_year", "bio", "city", "phone", "skills", "contact_email", "telegram_url", "github_url", "open_to_internships", "is_public"]
        labels = {"middle_name": "Отчество", "photo": "Фотография", "specialty": "Специальность", "course": "Курс", "group_name": "Группа", "admission_year": "Год поступления", "bio": "О себе", "city": "Город", "phone": "Телефон", "skills": "Навыки", "contact_email": "Публичная почта (оставь пустой, если не нужна)", "telegram_url": "Ссылка на Telegram", "github_url": "Ссылка на GitHub", "open_to_internships": "Открыт(а) к стажировкам", "is_public": "Показывать публичное портфолио"}
        widgets = {"bio": forms.Textarea(attrs={"rows": 5}), "skills": forms.CheckboxSelectMultiple()}

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop("user")
        super().__init__(*args, **kwargs)
        self.fields["first_name"].initial = self.user.first_name
        self.fields["last_name"].initial = self.user.last_name
        self.fields["email"].initial = self.user.email
        self.fields["specialty"].queryset = Specialty.objects.filter(is_active=True)
        self.fields["skills"].queryset = Skill.objects.order_by("name")
        self.fields["course"].min_value = 1
        self.fields["course"].max_value = 6

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError("Эта почта уже используется другим аккаунтом.")
        return email

    def clean_photo(self):
        return validate_image(self.cleaned_data.get("photo"))

    def save(self, commit=True):
        profile = super().save(commit=False)
        self.user.first_name = self.cleaned_data["first_name"]
        self.user.last_name = self.cleaned_data["last_name"]
        self.user.email = self.cleaned_data["email"]
        if commit:
            self.user.save()
            profile.save()
            self.save_m2m()
        return profile


class AchievementForm(forms.ModelForm):
    class Meta:
        model = Achievement
        fields = ["title", "description", "achievement_type", "date_received", "document"]
        labels = {"title": "Название", "description": "Описание", "achievement_type": "Тип", "date_received": "Дата получения", "document": "Документ (PDF, JPEG или PNG; до 10 МБ)"}
        widgets = {"date_received": forms.DateInput(attrs={"type": "date"})}

    def clean_document(self):
        upload = self.cleaned_data.get("document")
        if not upload:
            return upload
        if upload.size > 10 * 1024 * 1024:
            raise forms.ValidationError("Документ должен быть не больше 10 МБ.")
        ext = Path(upload.name).suffix.lower()
        if ext not in {".pdf", ".jpg", ".jpeg", ".png"}:
            raise forms.ValidationError("Разрешены только PDF, JPEG и PNG.")
        head = upload.read(8)
        upload.seek(0)
        if ext == ".pdf" and not head.startswith(b"%PDF-"):
            raise forms.ValidationError("Содержимое файла не соответствует формату PDF.")
        if ext in {".jpg", ".jpeg", ".png"}:
            validate_image(upload)
        return upload


class ProjectForm(forms.ModelForm):
    media_files = MultipleFileField(
        required=False,
        label="Дополнительные фото, GIF или видео",
        help_text="До 8 файлов. Фото/GIF до 12 МБ, видео MP4/WebM до 100 МБ.",
        widget=MultipleFileInput(attrs={"accept": "image/jpeg,image/png,image/webp,image/gif,video/mp4,video/webm"}),
    )
    class Meta:
        model = Project
        fields = ["title", "description", "technologies", "tags", "zin_stamp", "image", "project_link"]
        labels = {"title": "Название", "description": "Описание", "technologies": "Технологии", "tags": "Метки через запятую", "zin_stamp": "Штамп в зин-коллаже", "image": "Изображение (до 5 МБ)", "project_link": "Ссылка на проект"}
        help_texts = {"tags": "Например: дизайн, практика, командная работа. До 12 меток по 40 символов."}
        widgets = {"description": forms.Textarea(attrs={"rows": 5})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["zin_stamp"].required = False

    def clean_zin_stamp(self):
        return self.cleaned_data.get("zin_stamp") or "study"

    def clean_image(self):
        return validate_image(self.cleaned_data.get("image"))

    def clean_tags(self):
        return normalize_tags(self.cleaned_data.get("tags", ""))

    def clean_media_files(self):
        uploads = self.cleaned_data.get("media_files", [])
        if len(uploads) > 8:
            raise forms.ValidationError("К проекту можно добавить не больше 8 файлов за раз.")
        cleaned = []
        for upload in uploads:
            try:
                cleaned.append(validate_post_media(upload))
            except ValidationError as error:
                raise forms.ValidationError(f"{upload.name}: {error.messages[0]}")
        return cleaned


class PortfolioPostForm(forms.ModelForm):
    media_files = MultipleFileField(
        required=False,
        label="Фото, GIF, видео или музыка",
        help_text="До 8 файлов за раз. Фото/GIF до 12 МБ, видео до 100 МБ, аудио до 50 МБ. Поддерживаются MP3, WAV, OGG, M4A и FLAC.",
        widget=MultipleFileInput(attrs={"accept": "image/jpeg,image/png,image/webp,image/gif,video/mp4,video/webm,audio/mpeg,audio/wav,audio/ogg,audio/mp4,audio/flac,.mp3,.wav,.ogg,.m4a,.flac"}),
    )

    class Meta:
        model = PortfolioPost
        fields = ["title", "category", "artist_name", "release_year", "body", "tags", "is_published"]
        labels = {
            "title": "Заголовок",
            "category": "Раздел портфолио",
            "artist_name": "Исполнитель / группа",
            "release_year": "Год выпуска",
            "body": "Описание",
            "tags": "Метки через запятую",
            "is_published": "Показывать в публичном портфолио",
        }
        help_texts = {"tags": "Например: UI, практика, командная работа. До 12 меток по 40 символов."}
        widgets = {"body": forms.Textarea(attrs={"rows": 7, "placeholder": "Что ты сделал(а), чему научился(ась), что хочется показать?"})}

    def clean_release_year(self):
        year = self.cleaned_data.get("release_year")
        if year and not 1900 <= year <= date.today().year + 1:
            raise forms.ValidationError("Укажи год от 1900 до следующего года.")
        return year

    def clean_tags(self):
        return normalize_tags(self.cleaned_data.get("tags", ""))

    def clean_media_files(self):
        uploads = self.cleaned_data.get("media_files", [])
        if len(uploads) > 8:
            raise forms.ValidationError("К одной публикации можно добавить не больше 8 файлов за раз.")
        clean_uploads = []
        for upload in uploads:
            try:
                clean_uploads.append(validate_post_media(upload))
            except ValidationError as error:
                raise forms.ValidationError(f"{upload.name}: {error.messages[0]}")
        return clean_uploads


def normalize_tags(value):
    tags = []
    seen = set()
    for raw_tag in value.split(","):
        tag = " ".join(raw_tag.split()).strip().lstrip("#")
        if not tag:
            continue
        if len(tag) > 40:
            raise forms.ValidationError("Каждая метка должна быть не длиннее 40 символов.")
        normalized = tag.casefold()
        if normalized not in seen:
            seen.add(normalized)
            tags.append(tag)
    if len(tags) > 12:
        raise forms.ValidationError("Можно добавить не больше 12 меток.")
    return ", ".join(tags)


class PersonalPageForm(forms.ModelForm):
    page_blocks = forms.CharField(widget=forms.HiddenInput)

    class Meta:
        model = StudentProfile
        fields = ["page_title", "page_tagline", "page_status", "open_to_internships", "contact_email", "telegram_url", "github_url", "page_theme", "page_accent", "page_custom_accent", "page_custom_background", "page_art", "page_layout", "page_decoration", "page_blocks"]
        labels = {"page_title": "Название страницы", "page_tagline": "Короткая подпись", "page_status": "Сейчас я…", "open_to_internships": "Открыт(а) к стажировкам", "contact_email": "Публичная почта (если хочешь)", "telegram_url": "Ссылка на Telegram", "github_url": "Ссылка на GitHub", "page_custom_accent": "Свой цвет ссылок и акцентов", "page_custom_background": "Свой цвет фона страницы", "page_layout": "Макет блоков", "page_decoration": "Украшения"}
        help_texts = {"page_custom_accent": "Выбери любой цвет — он появится в ссылках и акцентных деталях.", "page_custom_background": "Цвет применяется к листу портфолио. В теме «Эмо-зин» по умолчанию сохраняется тёмный фон."}
        widgets = {"page_status": forms.TextInput(attrs={"placeholder": "Например: собираю маленький игровой проект"}), "page_art": forms.FileInput(attrs={"id": "page-art-file", "hidden": True})}

    DEFAULT_BLOCKS = [
        {"type": "about", "title": "Обо мне", "content": "", "url": "", "width": "full"},
        {"type": "posts", "title": "Публикации", "content": "", "url": "", "width": "full"},
        {"type": "skills", "title": "Навыки", "content": "", "url": "", "width": "half"},
        {"type": "projects", "title": "Проекты", "content": "", "url": "", "width": "full"},
        {"type": "achievements", "title": "Достижения", "content": "", "url": "", "width": "full"},
        {"type": "guestbook", "title": "Гостевая книга", "content": "", "url": "", "width": "full"},
    ]
    ALLOWED_BLOCKS = {"about", "skills", "projects", "achievements", "posts", "guestbook", "note", "link", "sticker", "divider", "canvas"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        blocks = self.initial.get("page_blocks") or self.DEFAULT_BLOCKS
        if not self.is_bound:
            self.initial["page_blocks"] = json.dumps(blocks, ensure_ascii=False)
        self.fields["page_custom_accent"].widget = forms.TextInput(attrs={"type": "color"})
        self.fields["page_custom_background"].widget = forms.TextInput(attrs={"type": "color"})
        for name, help_text in self.Meta.help_texts.items():
            self.fields[name].help_text = help_text

    def clean_page_custom_accent(self):
        value = self.cleaned_data["page_custom_accent"]
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise forms.ValidationError("Выбери корректный цвет.")
        return value.lower()

    def clean_page_custom_background(self):
        value = self.cleaned_data["page_custom_background"]
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise forms.ValidationError("Выбери корректный цвет.")
        return value.lower()

    def clean_page_art(self):
        return validate_image(self.cleaned_data.get("page_art"))

    def clean_telegram_url(self):
        return self._clean_social_url("telegram_url")

    def clean_github_url(self):
        return self._clean_social_url("github_url")

    def _clean_social_url(self, field_name):
        value = self.cleaned_data.get(field_name, "")
        if value:
            try:
                URLValidator(schemes=["http", "https"])(value)
            except ValidationError:
                raise forms.ValidationError("Укажи ссылку с http:// или https://.")
        return value

    def clean_page_blocks(self):
        raw = self.cleaned_data["page_blocks"]
        if len(raw) > 50000:
            raise forms.ValidationError("Слишком большой список блоков.")
        try:
            blocks = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            raise forms.ValidationError("Не удалось прочитать блоки страницы. Обнови редактор и попробуй ещё раз.")
        if not isinstance(blocks, list) or len(blocks) > 24:
            raise forms.ValidationError("На странице может быть до 24 блоков.")
        validate_url = URLValidator(schemes=["http", "https"])
        cleaned = []
        for block in blocks:
            if not isinstance(block, dict):
                raise forms.ValidationError("В списке есть неизвестный тип блока.")
            block_type = block.get("type")
            if not isinstance(block_type, str) or block_type not in self.ALLOWED_BLOCKS:
                raise forms.ValidationError("В списке есть неизвестный тип блока.")
            title = str(block.get("title", ""))[:80]
            content = str(block.get("content", ""))[:1800]
            url = str(block.get("url", ""))[:500]
            width = block.get("width", "full")
            if not isinstance(width, str) or width not in {"full", "half"}:
                width = "full"
            if block_type == "link" and url:
                try:
                    validate_url(url)
                except ValidationError:
                    raise forms.ValidationError("Для блока-ссылки укажи полный адрес, начинающийся с http:// или https://.")
            if block_type in {"note", "link", "sticker"} and not (title or content or url):
                raise forms.ValidationError("Заполни хотя бы одно поле пользовательского блока.")
            cleaned.append({"type": block_type, "title": title, "content": content, "url": url, "width": width})
        return cleaned


class GuestbookForm(forms.ModelForm):
    class Meta:
        model = GuestbookEntry
        fields = ["author_name", "message"]
        labels = {"author_name": "Как тебя подписать", "message": "Сообщение"}
        widgets = {"message": forms.Textarea(attrs={"rows": 3, "maxlength": 600, "placeholder": "Оставь пару добрых слов…"})}


class PortfolioReviewForm(forms.ModelForm):
    class Meta:
        from portfolio.models import PortfolioReview
        model = PortfolioReview
        fields = ["reviewer_name", "communication", "craft", "process", "completeness", "comment"]
        labels = {
            "reviewer_name": "Ваше имя",
            "communication": "Подача и структура",
            "craft": "Качество работ",
            "process": "Описание процесса",
            "completeness": "Полнота портфолио",
            "comment": "Комментарий для студента",
        }
        widgets = {"comment": forms.Textarea(attrs={"rows": 5, "maxlength": 3000})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in ("communication", "craft", "process", "completeness"):
            self.fields[field] = forms.ChoiceField(
                label=self.fields[field].label,
                choices=[(value, f"{value} / 5") for value in range(1, 6)],
            )


class PortfolioTrackMetadataForm(forms.Form):
    track_number = forms.IntegerField(min_value=1, max_value=999, label="Номер трека")
    duration = forms.CharField(max_length=8, label="Длительность (мм:сс или чч:мм:сс)")

    def clean_duration(self):
        value = self.cleaned_data["duration"].strip()
        parts = value.split(":")
        if len(parts) not in (2, 3) or not all(part.isdigit() for part in parts):
            raise forms.ValidationError("Укажи длительность в формате 3:42 или 1:03:42.")
        if len(parts[-1]) != 2 or not 0 <= int(parts[-1]) <= 59:
            raise forms.ValidationError("Секунды должны быть от 00 до 59.")
        if len(parts) == 2:
            minutes, seconds = map(int, parts)
            if not 0 <= minutes <= 999:
                raise forms.ValidationError("Проверь количество минут.")
            total = minutes * 60 + seconds
        else:
            hours, minutes, seconds = map(int, parts)
            if not 0 <= minutes <= 59 or not 0 <= hours <= 99:
                raise forms.ValidationError("Для формата с часами минуты должны быть от 00 до 59.")
            total = hours * 3600 + minutes * 60 + seconds
        if total <= 0 or total > 359999:
            raise forms.ValidationError("Длительность должна быть больше нуля и меньше 100 часов.")
        self.duration_seconds = total
        return value


class BackupRestoreForm(forms.Form):
    confirm_restore = forms.BooleanField(label="Понимаю, что настройки профиля будут заменены, а записи с совпадающими названиями пропущены.")
    backup_file = forms.FileField(
        label="Архив портфолио (.zip)",
        help_text="Архив, созданный этим приложением; размер до 300 МБ.",
    )

    def clean_backup_file(self):
        upload = self.cleaned_data["backup_file"]
        if upload.size > 300 * 1024 * 1024:
            raise forms.ValidationError("Архив не должен превышать 300 МБ.")
        if not upload.name.lower().endswith(".zip"):
            raise forms.ValidationError("Выбери ZIP-архив портфолио.")
        return upload
