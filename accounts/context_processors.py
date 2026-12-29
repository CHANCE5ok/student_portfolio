from django.conf import settings


def brand_assets(request):
    logo_asset = next(
        (name for name in ("images/ekeb-logo.png", "images/img.png") if (settings.BASE_DIR / "static" / name).is_file()),
        "",
    )
    return {"logo_asset": logo_asset}
