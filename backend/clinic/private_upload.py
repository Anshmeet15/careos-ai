from django.http import FileResponse, Http404
from rest_framework.exceptions import ValidationError

from .documents import image_content


def evidence_bytes(upload):
    if upload.size > 8 * 1024 * 1024:
        raise ValidationError({"file": "Choose a file no larger than 8 MiB."})
    header = upload.read(5)
    upload.seek(0)
    if header == b"%PDF-":
        data = upload.read()
        if not data.rstrip().endswith(b"%%EOF"):
            raise ValidationError({"file": "Choose a valid PDF."})
        return data, "pdf", "application/pdf"
    return image_content(upload)


def download(file, mime):
    if not file:
        raise Http404
    try:
        stream = file.open("rb")
    except FileNotFoundError as error:
        raise Http404 from error
    response = FileResponse(stream, content_type=mime, as_attachment=True)
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "sandbox"
    return response
