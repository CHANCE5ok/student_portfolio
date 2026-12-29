from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivateDocumentStorage(FileSystemStorage):
    def __init__(self, location=None, base_url=None):
        super().__init__(location or settings.PRIVATE_MEDIA_ROOT, base_url or settings.PRIVATE_MEDIA_URL)
