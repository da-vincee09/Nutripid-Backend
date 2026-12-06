import uuid
import requests
from core.config import settings

PROFILE_BUCKET = "profile-images"
MEAL_BUCKET = "meal-images"
BUCKET = PROFILE_BUCKET  # kept in case other modules import it
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB, matches bucket limit


class StorageUploadError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def _upload(
    bucket: str,
    object_path: str,
    file_bytes: bytes,
    content_type: str,
    upsert: bool,
) -> str:
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise StorageUploadError(
            f"Unsupported image type: {content_type}. "
            f"Allowed: {', '.join(sorted(ALLOWED_CONTENT_TYPES))}",
            status_code=422,
        )

    if len(file_bytes) > MAX_SIZE_BYTES:
        raise StorageUploadError(
            "Image exceeds the 5 MB size limit.",
            status_code=422,
        )

    upload_url = f"{settings.SUPABASE_URL}/storage/v1/object/{bucket}/{object_path}"

    try:
        response = requests.put(
            upload_url,
            headers={
                "Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
                "Content-Type": content_type,
                "x-upsert": "true" if upsert else "false",
            },
            data=file_bytes,
            timeout=15,
        )
    except requests.RequestException:
        raise StorageUploadError("Could not reach storage.", status_code=502)

    if response.status_code not in (200, 201):
        raise StorageUploadError(
            f"Upload to storage failed: {response.text}",
            status_code=502,
        )

    return f"{settings.SUPABASE_URL}/storage/v1/object/public/{bucket}/{object_path}"


def upload_profile_image(
    file_bytes: bytes,
    content_type: str,
    auth_id: uuid.UUID,
) -> str:
    extension = content_type.split("/")[-1]
    return _upload(
        PROFILE_BUCKET, f"{auth_id}.{extension}", file_bytes, content_type, upsert=True
    )


def upload_meal_image(file_bytes: bytes, content_type: str) -> str:
    # Random name: the image can be uploaded before the meal exists, and a
    # new URL per upload means browsers never show a stale cached image.
    extension = content_type.split("/")[-1]
    return _upload(
        MEAL_BUCKET, f"{uuid.uuid4()}.{extension}", file_bytes, content_type, upsert=False
    )