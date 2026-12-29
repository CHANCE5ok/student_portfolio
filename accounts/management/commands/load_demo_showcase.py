from pathlib import Path

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management import BaseCommand, call_command
from django.db import transaction

from achievements.models import Achievement
from portfolio.models import PortfolioPost, PortfolioPostMedia, Skill, Specialty, StudentProfile
from projects.models import Project


SHOWCASE = [
    {
        "username": "demo_mira", "first": "Мира", "last": "Лаврова", "asset": "mira-zine.jpg",
        "extra_project": ("Обложка студенческого зина", "Собрала обложку из скана тушевой иллюстрации и двух цветов ризографской печати. Проверила читаемость в маленьком размере и подготовила вариант для чёрно-белого принтера.", "Krita · печатная подготовка", "ui"),
        "achievement": ("Финал конкурса учебных изданий", "Макет зина вошёл в подборку работ весеннего студенческого смотра (демонстрационный пример).", "competition"),
        "post": ("Черновик зина перед печатью", "Проверила развороты на обычном принтере, поправила поля и оставила заметки к следующей версии. На фото — рабочий стол и макет.", "process"),
    },
    {
        "username": "demo_ilya", "first": "Илья", "last": "Корнеев", "asset": "ilya-game.jpg",
        "extra_project": ("Прототип: последний автобус", "Небольшой платформер на Pygame: управление, столкновения и один уровень. После теста одногруппников добавил контрастные платформы и подсказку управления.", "Python · Pygame · Git", "code"),
        "achievement": ("Командная номинация на учебном хакатоне", "Команда показала игровой прототип и получила отметку жюри за понятное управление (демонстрационный пример).", "competition"),
        "post": ("Как устроен первый уровень", "Сначала уровень был слишком длинным. Разбил его на короткие участки и проверил прыжки на клавиатуре.", "process"),
    },
    {
        "username": "demo_sonya", "first": "Соня", "last": "Белова", "asset": "sonya-window.jpg",
        "extra_project": ("Окно и базилик: фотозаметки", "Серия из пяти кадров о свете на подоконнике и росте базилика. Подобрала подписи, собрала страницу дневника и оставила исходные цвета снимков.", "мобильная фотография · редактура", "pet"),
        "achievement": ("Публикация в учебном альманахе", "Фотозаметка о наблюдениях за городским двором включена в демонстрационный выпуск альманаха.", "other"),
        "post": ("Новая серия у окна", "Сняла те же растения в пасмурный день: цвет получился спокойнее, зато видны новые листья.", "coursework"),
    },
    {
        "username": "demo_asya", "first": "Ася", "last": "Нестерова", "asset": "asya-print.jpg",
        "profile": {"page_title": "asya / листы и краска", "page_tagline": "плакаты, ручная печать и заметки с мастерской", "page_status": "сушу пробный тираж", "page_theme": "risograph", "page_accent": "rose", "page_custom_accent": "#9E1B32", "page_custom_background": "#F4EFE6", "page_layout": "collage", "page_decoration": "none", "specialty": "Графический дизайн", "course": 2, "group_name": "ДИ-21", "admission_year": 2025, "city": "Казань", "bio": "Делаю учебные плакаты и небольшие печатные штуки. Люблю ограниченную палитру, ручные фактуры и проверять макет на бумаге, а не только на экране.", "contact_email": "asya@example.com", "open_to_internships": True, "page_blocks": [{"type": "about", "title": "ОБО МНЕ", "content": "", "url": "", "width": "full"}, {"type": "projects", "title": "РАБОТЫ", "content": "", "url": "", "width": "full"}, {"type": "posts", "title": "ЗАПИСИ И ПРОЦЕСС", "content": "", "url": "", "width": "full"}, {"type": "skills", "title": "ИНСТРУМЕНТЫ", "content": "", "url": "", "width": "half"}, {"type": "achievements", "title": "УЧЁБА И ПОКАЗЫ", "content": "", "url": "", "width": "half"}]},
          "skills": ["Композиция", "Типографика", "Ризограф", "Подготовка макетов"],
          "extra_project": ("Два цвета — один двор", "Серия плакатов о знакомых городских местах. Собрала модульную сетку, сделала цветоделение и отметила несовпадение слоёв как часть печатной фактуры.", "Inkscape · ризограф · верстка", "ui"),
          "achievement": ("Показ учебных плакатов", "Работа представлена на внутреннем просмотре кафедры; в примере показан формат достижений, запись вымышленная.", "other"),
          "post": ("Пробный оттиск", "На первом проходе краска легла плотнее у края. Сохранила пробу рядом с поправленным макетом.", "process")},
    {
        "username": "demo_timur", "first": "Тимур", "last": "Сафин", "asset": "timur-circuit.jpg",
        "profile": {"page_title": "Тимур / маленькая электроника", "page_tagline": "собираю, измеряю, записываю, что сломалось", "page_status": "светодиод мигает как задумано", "page_theme": "library", "page_accent": "blue", "page_custom_accent": "#2B4C7E", "page_custom_background": "#F4EFE6", "page_layout": "sidebar", "page_decoration": "none", "specialty": "Информационные системы и программирование", "course": 2, "group_name": "ИС-23", "admission_year": 2025, "city": "Омск", "bio": "Мне интересны небольшие устройства и понятные инструкции к ним. Собираю прототипы на макетной плате, фотографирую этапы и стараюсь подписывать каждый провод.", "contact_email": "timur@example.com", "open_to_internships": True, "page_blocks": [{"type": "about", "title": "КТО Я", "content": "", "url": "", "width": "full"}, {"type": "projects", "title": "СБОРКИ", "content": "", "url": "", "width": "full"}, {"type": "posts", "title": "ДНЕВНИК ПРОТОТИПА", "content": "", "url": "", "width": "full"}, {"type": "skills", "title": "НАВЫКИ", "content": "", "url": "", "width": "half"}, {"type": "achievements", "title": "УЧЁБА", "content": "", "url": "", "width": "half"}]},
          "skills": ["Python", "Основы электроники", "Макетирование", "Технические инструкции"],
          "extra_project": ("Индикатор влажности для растений", "Учебный макет считывает показания датчика и меняет цвет светодиода. Пока это прототип: корпус и питание ещё нужно доработать.", "Arduino · датчик · макетная плата", "code"),
          "achievement": ("Защита учебного прототипа", "Демонстрационный пример записи о защите проекта и полученной обратной связи преподавателя.", "other"),
          "post": ("Провода и первая проверка", "Перед подачей питания сверил схему, проверил соединения и записал показания датчика в трёх условиях.", "process")},
    {
        "username": "demo_lera", "first": "Лера", "last": "Ким", "asset": "lera-textile.jpg",
        "profile": {"page_title": "Лера / вещи с продолжением", "page_tagline": "текстиль, заплатки и вещи, которым дали второй шанс", "page_status": "нашла ткань для следующей сумки", "page_theme": "pop", "page_accent": "gold", "page_custom_accent": "#C99A3B", "page_custom_background": "#FFF4A6", "page_layout": "collage", "page_decoration": "flowers", "specialty": "Дизайн одежды и текстиля", "course": 3, "group_name": "ДО-31", "admission_year": 2024, "city": "Томск", "bio": "Переделываю старые вещи и учусь строить выкройки. В портфолио оставляю заметки о материалах, примерках и том, что пришлось переделать.", "contact_email": "lera@example.com", "open_to_internships": True, "page_blocks": [{"type": "about", "title": "ПРИВЕТ, Я ЛЕРА", "content": "", "url": "", "width": "full"}, {"type": "projects", "title": "ТЕКСТИЛЬНЫЕ РАБОТЫ", "content": "", "url": "", "width": "full"}, {"type": "posts", "title": "МАТЕРИАЛЫ И ПРОЦЕСС", "content": "", "url": "", "width": "full"}, {"type": "skills", "title": "ЧТО УМЕЮ", "content": "", "url": "", "width": "half"}, {"type": "achievements", "title": "УЧЁБА", "content": "", "url": "", "width": "half"}]},
          "skills": ["Основы конструирования", "Ручной шов", "Подбор материалов", "Апсайклинг"],
          "extra_project": ("Сумка из остатков ткани", "Сшила вместительную сумку из обрезков хлопка и старых джинсов. Укрепила ручки, добавила внутренний карман и записала, что изменить в следующей версии.", "текстиль · выкройка · ручной шов", "pet"),
          "achievement": ("Учебный просмотр коллекции", "Капсула из переработанных материалов показана на учебном просмотре (демонстрационная запись).", "other"),
          "post": ("Почему оставила видимую заплатку", "Сначала хотела спрятать шов, но пробный образец выглядел аккуратнее с контрастной заплаткой. Оставила её как часть конструкции.", "process")},
    {
        "username": "demo_polya", "first": "Полина", "last": "Громова", "asset": "polya-illustration.jpg",
        "profile": {"page_title": "Полина / истории на полях", "page_tagline": "акварель, маленькие книги и лесные персонажи", "page_status": "ищу цвет для обложки", "page_theme": "garden", "page_accent": "mint", "page_custom_accent": "#55745A", "page_custom_background": "#F3EEDB", "page_layout": "stack", "page_decoration": "flowers", "specialty": "Иллюстрация и визуальные коммуникации", "course": 1, "group_name": "ДИ-12", "admission_year": 2026, "city": "Казань", "bio": "Рисую небольшие истории и учусь собирать их в цельные издания. Здесь показываю эскизы, цветовые пробы и учебные развороты — вместе с тем, что пришлось переделать.", "contact_email": "polya@example.com", "open_to_internships": False, "page_blocks": [{"type": "about", "title": "МОЯ МАСТЕРСКАЯ", "content": "", "url": "", "width": "full"}, {"type": "projects", "title": "КНИЖКИ И РИСУНКИ", "content": "", "url": "", "width": "full"}, {"type": "posts", "title": "ЗАМЕТКИ В ПРОЦЕССЕ", "content": "", "url": "", "width": "full"}, {"type": "skills", "title": "МАТЕРИАЛЫ", "content": "", "url": "", "width": "half"}, {"type": "achievements", "title": "УЧЁБА", "content": "", "url": "", "width": "half"}]},
          "skills": ["Акварель", "Композиция", "Раскадровка", "Макет книги"],
          "extra_project": ("Маленький атлас городских птиц", "Учебный макет книжки-карманки: шесть птиц, которых часто видно во дворе колледжа. Сделала силуэтные эскизы, цветовые пробы и бумажный макет.", "акварель · цветной карандаш · InDesign", "study"),
          "achievement": ("Просмотр книжной иллюстрации", "На учебном просмотре отдельно отметили цельность цветовой серии (демонстрационная запись).", "other"),
          "post": ("Проба обложки", "Сравнила две версии: с плотным цветом и с большим количеством бумаги. Пока оставила вторую.", "coursework")},

    {
        "username": "demo_yana", "first": "Яна", "last": "Соколова", "asset": "sonya-window.jpg", "paint_asset": "paint-yana.png",
        "profile": {"page_title": "Яна / полевые заметки", "page_tagline": "собираю маленькие истории вокруг", "page_status": "свет после дождя", "page_theme": "garden", "page_accent": "mint", "page_custom_accent": "#697755", "page_custom_background": "#F4EDDF", "page_layout": "collage", "page_decoration": "flowers", "specialty": "Медиа и коммуникации", "course": 2, "group_name": "МК-22", "admission_year": 2025, "city": "Казань", "bio": "Снимаю знакомые места и веду полевой блокнот: оставляю рядом фотографии, быстрые зарисовки и короткие подписи. Страницу собрала как разворот тетради.", "contact_email": "yana@example.com", "open_to_internships": False, "page_blocks": [{"type": "canvas", "title": "МОЙ ЭСКИЗ / ПОЛЕВОЙ БЛОКНОТ", "content": "", "url": "", "width": "full"}, {"type": "about", "title": "ОБО МНЕ", "content": "", "url": "", "width": "full"}, {"type": "projects", "title": "ПОЛЕВЫЕ ЗАМЕТКИ", "content": "", "url": "", "width": "full"}, {"type": "posts", "title": "ИЗ БЛОКНОТА", "content": "", "url": "", "width": "full"}, {"type": "skills", "title": "ИНСТРУМЕНТЫ", "content": "", "url": "", "width": "half"}, {"type": "achievements", "title": "УЧЁБА", "content": "", "url": "", "width": "half"}]},
        "skills": ["Фотография", "Визуальный дневник", "Композиция", "Редактура"],
        "extra_project": ("Окно после дождя", "Небольшая серия снимков и зарисовок. Для страницы придумала интерфейс полевого блокнота и нарисовала его на холсте редактора.", "фотография · заметки · встроенный Paint", "ui"),
        "achievement": ("Серия для учебного альманаха", "Демонстрационная запись: подборка снимков и заметок для учебного выпуска.", "other"),
        "post": ("Три цвета одного двора", "Сверила снимки в разное время дня и оставила рядом короткие наблюдения о свете.", "process"),
    },
    {
        "username": "demo_roma", "first": "Рома", "last": "Крылов", "asset": "mira-zine.jpg", "paint_asset": "paint-roma.png",
        "profile": {"page_title": "РОМА.EXE / черновик №06", "page_tagline": "короткие звуковые заметки и маленькие сборки", "page_status": "сохраняю версию 0.6", "page_theme": "emo", "page_accent": "rose", "page_custom_accent": "#ED6B91", "page_custom_background": "#211D22", "page_layout": "sidebar", "page_decoration": "none", "specialty": "Информационные системы и программирование", "course": 2, "group_name": "ИС-24", "admission_year": 2025, "city": "Омск", "bio": "Пробую соединять простые звуковые петли, интерфейсы и короткие заметки о процессе. На странице оставляю черновики и подписи к тому, что ещё предстоит поправить.", "contact_email": "roma@example.com", "open_to_internships": True, "page_blocks": [{"type": "canvas", "title": "ЭСКИЗ / ЧЕРНОВИК ИНТЕРФЕЙСА", "content": "", "url": "", "width": "full"}, {"type": "about", "title": "О ПРОЕКТЕ", "content": "", "url": "", "width": "full"}, {"type": "projects", "title": "СБОРКИ", "content": "", "url": "", "width": "full"}, {"type": "posts", "title": "ЗАМЕТКИ", "content": "", "url": "", "width": "full"}, {"type": "skills", "title": "ИНСТРУМЕНТЫ", "content": "", "url": "", "width": "half"}, {"type": "achievements", "title": "УЧЁБА", "content": "", "url": "", "width": "half"}]},
        "skills": ["Python", "Запись звука", "Редактура интерфейса", "Git"],
        "extra_project": ("Шумовой дневник", "Черновой интерфейс для коротких полевых записей: меню, текущая сборка и заметки нарисованы во встроенном Paint.", "Python · звук · макетирование", "code"),
        "achievement": ("Показ учебного прототипа", "Демонстрационная запись о показе звукового прототипа и его интерфейса.", "other"),
        "post": ("Сначала записать, потом чинить", "Сохранил несколько коротких проб и пометил, какие переходы нужно пересобрать.", "process"),
    },
]


class Command(BaseCommand):
    help = "Добавляет разнообразные вымышленные демонстрационные портфолио и изображения без лиц."

    def add_arguments(self, parser):
        parser.add_argument("--reset-demo", action="store_true", help="Восстановить исходные данные демо-профилей.")

    def handle(self, *args, **options):
        if options.get("reset_demo"):
            call_command("load_demo_portfolios", "--refresh-existing", stdout=self.stdout)
        else:
            call_command("load_demo_portfolios", stdout=self.stdout)
        asset_dir = Path(__file__).resolve().parents[3] / "static" / "images" / "demo_gallery"
        for item in SHOWCASE:
            with transaction.atomic():
                user, created = User.objects.get_or_create(
                    username=item["username"],
                    defaults={"email": f"{item['username']}@example.com", "first_name": item["first"], "last_name": item["last"], "is_active": False},
                )
                if created:
                    user.set_unusable_password()
                    user.save(update_fields=["password"])
                profile, _ = StudentProfile.objects.get_or_create(user=user)
                if not profile.is_demo and not created:
                    self.stdout.write(self.style.WARNING(f"Пропущен обычный аккаунт: {item['username']}"))
                    continue
                profile.is_demo = True
                profile.is_public = True
                if "profile" in item:
                    for field, value in item["profile"].items():
                        if field == "specialty":
                            value, _ = Specialty.objects.get_or_create(name=value)
                        setattr(profile, field, value)
                    profile.is_public = True
                    profile.save()
                    profile.skills.set([Skill.objects.get_or_create(name=name)[0] for name in item["skills"]])
                if not any(block.get("type") == "posts" for block in profile.page_blocks or []):
                    profile.page_blocks = [*(profile.page_blocks or []), {"type": "posts", "title": "ПУБЛИКАЦИИ И ПРОЦЕСС", "content": "", "url": "", "width": "full"}]
                    profile.save(update_fields=["page_blocks", "updated_at"])
                if item.get("paint_asset") and not profile.page_art:
                    paint_name = item["paint_asset"]
                    profile.page_art.save(paint_name, ContentFile((asset_dir / paint_name).read_bytes()), save=True)
                if not profile.photo:
                    profile.photo.save(item["asset"], ContentFile((asset_dir / item["asset"]).read_bytes()), save=False)
                    profile.save(update_fields=["photo", "updated_at"])
                title, description, technologies, stamp = item["extra_project"]
                project, _ = Project.objects.get_or_create(student=profile, title=title, defaults={"description": description, "technologies": technologies, "zin_stamp": stamp})
                if not project.tags:
                    project.tags = {
                        "study": "учебная работа, пример",
                        "pet": "личный проект, пример",
                        "ui": "дизайн, пример",
                        "code": "код, пример",
                    }.get(stamp, "портфолио, пример")
                    project.save(update_fields=["tags"])
                if not project.image:
                    project.image.save(item["asset"], ContentFile((asset_dir / item["asset"]).read_bytes()), save=True)
                achievement_title, achievement_description, kind = item["achievement"]
                Achievement.objects.get_or_create(student=profile, title=achievement_title, defaults={"description": achievement_description, "achievement_type": kind})
                post_title, post_body, category = item["post"]
                post, created = PortfolioPost.objects.get_or_create(profile=profile, title=post_title, defaults={"body": post_body, "category": category, "is_published": True})
                if not post.tags:
                    post.tags = {
                        "project": "проект, пример",
                        "coursework": "учебная работа, пример",
                        "process": "процесс, пример",
                        "event": "мероприятие, пример",
                        "practice": "практика, пример",
                        "note": "заметка, пример",
                        "other": "портфолио, пример",
                    }.get(category, "портфолио, пример")
                    post.save(update_fields=["tags"])
                if not post.attachments.exists():
                    attachment = post.attachments.model(post=post, kind="image", caption="Учебный визуальный материал · демонстрационное изображение", position=0)
                    attachment.file.save(item["asset"], ContentFile((asset_dir / item["asset"]).read_bytes()), save=True)
            self.stdout.write(self.style.SUCCESS(f"Готово: {item['first']} {item['last']} — {profile.get_absolute_url() if hasattr(profile, 'get_absolute_url') else profile.public_id}"))

