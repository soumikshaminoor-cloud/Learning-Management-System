"""Upload validators: extension allow-list, size limit and magic-number sniffing."""
import os

from django.conf import settings
from django.core.exceptions import ValidationError

RESOURCE_EXTENSIONS = {"pdf", "doc", "docx", "ppt", "pptx", "xls", "xlsx", "txt"}
IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}

_ZIP = b"PK\x03\x04"
_OLE = b"\xd0\xcf\x11\xe0"
SIGNATURES = {
    "pdf": (b"%PDF",),
    "docx": (_ZIP,), "pptx": (_ZIP,), "xlsx": (_ZIP,),
    "doc": (_OLE,), "ppt": (_OLE,), "xls": (_OLE,),
}


def _check_size(f, max_mb):
    if f.size > max_mb * 1024 * 1024:
        raise ValidationError(f"File is too large (max {max_mb} MB).")


def validate_resource_file(f):
    ext = os.path.splitext(f.name)[1].lower().lstrip(".")
    if ext not in RESOURCE_EXTENSIONS:
        raise ValidationError("Unsupported file type. Allowed: " + ", ".join(sorted(RESOURCE_EXTENSIONS)) + ".")
    _check_size(f, settings.MAX_RESOURCE_UPLOAD_MB)
    pos = f.tell() if hasattr(f, "tell") else 0
    f.seek(0)
    head = f.read(2048)
    f.seek(pos if pos else 0)
    if ext == "txt":
        if b"\x00" in head:
            raise ValidationError("The file does not look like a plain text file.")
    elif not any(head.startswith(sig) for sig in SIGNATURES[ext]):
        raise ValidationError("The file contents do not match its extension.")


def validate_thumbnail(f):
    ext = os.path.splitext(f.name)[1].lower().lstrip(".")
    if ext not in IMAGE_EXTENSIONS:
        raise ValidationError("Thumbnails must be JPG, PNG or WebP images.")
    _check_size(f, settings.MAX_THUMBNAIL_UPLOAD_MB)

#Video Files validation
def validate_video_file(f):
    ext = os.path.splitext(f.name)[1].lower().lstrip(".")

    if ext not in {"mp4", "webm"}:
        raise ValidationError("Only MP4 and WebM videos are allowed.")

    _check_size(f, settings.MAX_VIDEO_UPLOAD_MB)

    pos = f.tell() if hasattr(f, "tell") else 0
    f.seek(0)
    head = f.read(16)
    f.seek(pos if pos else 0)

    if ext == "mp4" and (len(head) < 8 or head[4:8] != b"ftyp"):
        raise ValidationError("The file does not appear to be a valid MP4 video.")

    if ext == "webm" and not head.startswith(b"\x1a\x45\xdf\xa3"):
        raise ValidationError("The file does not appear to be a valid WebM video.")

def validate_profile_picture(image):
    allowed_extensions = {".jpg", ".jpeg", ".png", ".webp"}

    extension = os.path.splitext(image.name)[1].lower()

    # Check image extension
    if extension not in allowed_extensions:
        raise ValidationError(
            "Only JPG, JPEG, PNG and WEBP images are allowed."
        )

    # Check file size (maximum 2 MB)
    max_size = 2 * 1024 * 1024

    if image.size > max_size:
        raise ValidationError(
            "Profile picture cannot be larger than 2 MB."
        )

    # Verify actual image content
    from PIL import Image, UnidentifiedImageError

    try:
        image.seek(0)

        with Image.open(image) as img:
            if img.format not in {"JPEG", "PNG", "WEBP"}:
                raise ValidationError("Invalid image format.")

            img.verify()

        image.seek(0)

    except (UnidentifiedImageError, OSError):
        raise ValidationError("Please upload a valid image file.")