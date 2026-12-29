from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction

from achievements.models import Achievement
from portfolio.models import GuestbookEntry, Skill, Specialty, StudentProfile
from projects.models import Project


DEMOS = [
    {
        "username": "demo_mira",
        "first_name": "Мира",
        "last_name": "Лаврова",
        "email": "mira@example.com",
        "profile": {
            "page_title": "mira.txt / не удалять",
            "page_tagline": "комиксы, старые альбомы, заметки в 2:00 ночи",
            "page_status": "опять забыла зарядить наушники",
            "page_theme": "emo",
            "page_accent": "rose",
            "page_custom_accent": "#F04B78",
            "page_custom_background": "#211D25",
            "page_layout": "sidebar",
            "page_decoration": "stars",
            "specialty": "Дизайн и библиотечные системы",
            "course": 3,
            "group_name": "ДИ-31",
            "city": "Томск",
            "bio": "Я Мира, третий курс. Вечно таскаю чёрный блокнот и наушники. Рисую короткие комиксы — обычно про автобус, столовку и прочие эпичные вещи.",
            "contact_email": "mira@example.com",
            "open_to_internships": True,
            "page_blocks": [
                {"type": "about", "title": "ОБО МНЕ", "content": "", "url": "", "width": "full"},
                {"type": "skills", "title": "НАВЫКИ", "content": "", "url": "", "width": "half"},
                {"type": "note", "title": "не потерять", "content": "послушать: the used, paramore, и тот альбом, который Саша скиннула вчера", "url": "", "width": "half"},
                {"type": "projects", "title": "ПРОЕКТЫ", "content": "", "url": "", "width": "full"},
                {"type": "achievements", "title": "ПОБЕДЫ", "content": "", "url": "", "width": "half"},
                {"type": "guestbook", "title": "ГОСТЕВАЯ КНИГА", "content": "", "url": "", "width": "full"},
            ],
        },
        "skills": ["Иллюстрация", "Комикс", "Figma", "HTML и CSS"],
        "projects": [
            ("книжный клуб: карточки", "Сделала карточки для встреч клуба. На одной случайно остался след от кофе.", "Figma · печать", "ui"),
            ("комикс про 7 автобус", "Три страницы, дедлайн был вчера. Пока лежит в черновиках.", "Krita · тушь", "study"),
        ],
        "achievement": ("Фестиваль учебных зинов", "Финалистка студенческого конкурса", "competition"),
        "guest": ("Ася", "Очень хочу такую карточку для нашей книжной полки!"),
    },
    {
        "username": "demo_ilya",
        "first_name": "Илья",
        "last_name": "Корнеев",
        "email": "ilya@example.com",
        "profile": {
            "page_title": "ilya.exe // версия 0.8",
            "page_tagline": "делаю игры. иногда ломаю. потом чиню (обычно)",
            "page_status": "пиксели опять не по сетке",
            "page_theme": "pop",
            "page_accent": "gold",
            "page_custom_accent": "#F3376B",
            "page_custom_background": "#FFF266",
            "page_layout": "collage",
            "page_decoration": "sparkles",
            "specialty": "Программирование",
            "course": 2,
            "group_name": "ИС-22",
            "city": "Омск",
            "bio": "Илья, второй курс. Пишу маленькие игры на Python, рисую афиши для школьных концертов (да, я всё ещё помогаю школе) и спорю, какой альбом Sum 41 лучший.",
            "contact_email": "ilya@example.com",
            "open_to_internships": True,
            "page_blocks": [
                {"type": "about", "title": "ПРИВЕТ, ЭТО МОЯ МАСТЕРСКАЯ", "content": "", "url": "", "width": "full"},
                {"type": "projects", "title": "ПРОЕКТЫ", "content": "", "url": "", "width": "full"},
                {"type": "sticker", "title": "не трогать", "content": "не трогать\nя тут код дописываю >:|", "url": "", "width": "half"},
                {"type": "skills", "title": "НАВЫКИ", "content": "", "url": "", "width": "half"},
                {"type": "achievements", "title": "ПОБЕДЫ", "content": "", "url": "", "width": "full"},
                {"type": "guestbook", "title": "ГОСТЕВАЯ КНИГА", "content": "", "url": "", "width": "full"},
            ],
        },
        "skills": ["Python", "Геймдизайн", "Плакат", "Git"],
        "projects": [
            ("last bus home", "Маленькая игра, которую начал на паре. Пока можно только ходить и падать в яму.", "Python · Pygame", "pet"),
            ("афиша для концерта", "Собрал в Krita за вечер. Организаторы попросили сделать текст ещё крупнее.", "Krita · слои", "code"),
        ],
        "achievement": ("Хакатон выходного дня", "Командный приз за прототип игры", "competition"),
        "guest": ("Ника", "Красный экран загрузки — прямо в сердце!"),
    },
    {
        "username": "demo_sonya",
        "first_name": "Соня",
        "last_name": "Белова",
        "email": "sonya@example.com",
        "profile": {
            "page_title": "Соня / из окна видно двор",
            "page_tagline": "фото, комнатные растения и что сегодня было на обед",
            "page_status": "фикус вроде пустил новый лист",
            "page_theme": "cottage",
            "page_accent": "mint",
            "page_custom_accent": "#55745A",
            "page_custom_background": "#F3EEDB",
            "page_layout": "stack",
            "page_decoration": "flowers",
            "specialty": "Медиа и коммуникации",
            "course": 1,
            "group_name": "МК-11",
            "city": "Казань",
            "bio": "Соня, первый курс. Фоткаю на старый телефон, выращиваю базилик на окне и иногда записываю, что рассказывает соседка с пятого этажа. Тут всё это и лежит.",
            "contact_email": "",
            "open_to_internships": False,
            "page_blocks": [
                {"type": "about", "title": "МОЯ САДОВАЯ КОМНАТА", "content": "", "url": "", "width": "full"},
                {"type": "sticker", "title": "список на сегодня", "content": "купить грунт\nне забыть зонт\nотправить фотки Лене ✿", "url": "", "width": "half"},
                {"type": "skills", "title": "ЧЕМ ЗАНИМАЮСЬ", "content": "", "url": "", "width": "half"},
                {"type": "projects", "title": "ПРОЕКТЫ", "content": "", "url": "", "width": "full"},
                {"type": "achievements", "title": "ПОБЕДЫ", "content": "", "url": "", "width": "half"},
                {"type": "guestbook", "title": "ГОСТЕВАЯ КНИГА", "content": "", "url": "", "width": "full"},
            ],
        },
        "skills": ["Плёночная фотография", "Интервью", "Ботаника", "Верстка альбомов"],
        "projects": [
            ("окно 14:20", "Пыталась сфоткать базилик, в кадр опять попала батарея. Оставила как есть.", "телефон · дневной свет", "study"),
            ("дорога до колледжа", "Пять кадров по пути. Один смазанный, зато там голубь.", "фото · подписи", "pet"),
        ],
        "achievement": ("Неделя молодого автора", "Публикация в студенческом альманахе", "other"),
        "guest": None,
    },
]


class Command(BaseCommand):
    help = "Создаёт три демонстрационных портфолио, не меняя уже существующие аккаунты."

    def add_arguments(self, parser):
        parser.add_argument("--refresh-existing", action="store_true", help="Обновить содержимое уже имеющихся демо-портфолио.")

    def handle(self, *args, **options):
        for demo in DEMOS:
            user = User.objects.filter(username=demo["username"]).first()
            refresh = bool(user and options["refresh_existing"])
            if user and not refresh:
                self.stdout.write(f"Пропущен существующий аккаунт {demo['username']}.")
                continue
            if refresh and (not hasattr(user, "student_profile") or not user.student_profile.is_demo):
                self.stdout.write(f"Пропущен аккаунт, не отмеченный как демо: {demo['username']}.")
                continue
            with transaction.atomic():
                if not user:
                    user = User.objects.create_user(
                        username=demo["username"],
                        email=demo["email"],
                        first_name=demo["first_name"],
                        last_name=demo["last_name"],
                        is_active=False,
                    )
                    user.set_unusable_password()
                    user.save(update_fields=["password"])
                profile = user.student_profile
                if refresh:
                    profile.projects.all().delete()
                    profile.achievements.all().delete()
                    profile.guestbook_entries.all().delete()
                for field, value in demo["profile"].items():
                    if field == "specialty":
                        value, _ = Specialty.objects.get_or_create(name=value)
                    setattr(profile, field, value)
                profile.is_public = True
                profile.is_demo = True
                profile.save()
                profile.skills.set([Skill.objects.get_or_create(name=name)[0] for name in demo["skills"]])
                for title, description, technologies, stamp in demo["projects"]:
                    Project.objects.create(student=profile, title=title, description=description, technologies=technologies, zin_stamp=stamp)
                title, description, kind = demo["achievement"]
                Achievement.objects.create(student=profile, title=title, description=description, achievement_type=kind)
                if demo["guest"]:
                    author, message = demo["guest"]
                    GuestbookEntry.objects.create(profile=profile, author_name=author, message=message, is_approved=True)
            self.stdout.write(self.style.SUCCESS(f"Создано демо-портфолио: {demo['first_name']} {demo['last_name']} / {profile.public_id}"))
