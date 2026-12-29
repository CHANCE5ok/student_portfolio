from portfolio.models import PortfolioDesignVersion

DESIGN_FIELDS = (
    "page_title", "page_tagline", "page_status", "open_to_internships", "contact_email",
    "telegram_url", "github_url", "page_theme", "page_accent", "page_custom_accent",
    "page_custom_background", "page_art", "page_layout", "page_decoration", "page_blocks",
)


def capture_design(profile):
    result = {}
    for name in DESIGN_FIELDS:
        value = getattr(profile, name)
        if name == "page_art":
            value = value.name if value else ""
        result[name] = value
    return result


def save_design_version(profile, label, snapshot=None):
    version = PortfolioDesignVersion.objects.create(
        profile=profile,
        label=(label or "Сохранённая версия")[:120],
        snapshot=snapshot if snapshot is not None else capture_design(profile),
    )
    old_ids = list(profile.design_versions.order_by("-created_at", "-pk").values_list("pk", flat=True)[15:])
    if old_ids:
        PortfolioDesignVersion.objects.filter(pk__in=old_ids).delete()
    return version


def restore_design(profile, snapshot):
    for name in DESIGN_FIELDS:
        if name == "page_art":
            asset = snapshot.get(name, "")
            if asset and profile.page_art.storage.exists(asset):
                profile.page_art.name = asset
            else:
                profile.page_art.name = ""
        else:
            setattr(profile, name, snapshot.get(name, getattr(profile, name)))
    profile.save(update_fields=[*DESIGN_FIELDS, "updated_at"])
    return profile
