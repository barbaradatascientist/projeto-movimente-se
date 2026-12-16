"""Utilitários de imagem compartilhados (foto de perfil, capa de comunidade, fotos do feed)."""
import os
import uuid

from django.core.exceptions import ValidationError
from PIL import Image

ALLOWED_FORMATS = {'JPEG', 'PNG', 'WEBP'}
ALLOWED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}


def _random_path(folder, filename):
    """Nome aleatório: não expõe nem repete o nome original do arquivo."""
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        ext = '.jpg'
    return f'{folder}/{uuid.uuid4().hex}{ext}'


# Funções de nível de módulo (as migrations precisam conseguir referenciá-las).
def avatar_path(instance, filename):
    return _random_path('avatars', filename)


def community_cover_path(instance, filename):
    return _random_path('communities', filename)


def post_photo_path(instance, filename):
    return _random_path('posts', filename)


def make_image_validator(max_mb):
    def validate_image(file):
        if file.size > max_mb * 1024 * 1024:
            raise ValidationError(f'A imagem deve ter no máximo {max_mb} MB.')
        try:
            img = Image.open(file)
            fmt = img.format
        except Exception:
            raise ValidationError('O arquivo enviado não é uma imagem válida.')
        finally:
            file.seek(0)
        if fmt not in ALLOWED_FORMATS:
            raise ValidationError('Formato não suportado. Use JPG, PNG ou WEBP.')
    return validate_image


validate_avatar = make_image_validator(2)
validate_photo = make_image_validator(5)
