"""Auxiliares compartilhados pelos testes dos apps."""
import io
import os
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APITestCase

User = get_user_model()
# Uploads dos testes vão para uma pasta temporária (nunca para a pasta media/ real).
_MEDIA = tempfile.mkdtemp(prefix='movimente-test-media-')


def image_file(name='foto.png', fmt='PNG', size=(20, 20)):
    buf = io.BytesIO()
    Image.new('RGB', size, 'blue').save(buf, fmt)
    mime = {'PNG': 'image/png', 'JPEG': 'image/jpeg', 'GIF': 'image/gif'}[fmt]
    return SimpleUploadedFile(name, buf.getvalue(), content_type=mime)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'], MEDIA_ROOT=_MEDIA)
class BaseAPITest(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(_MEDIA, ignore_errors=True)
        os.makedirs(_MEDIA, exist_ok=True)

    def make_user(self, name):
        return User.objects.create_user(f'{name}@t.com', password='senha-forte-123', first_name=name)

    def login(self, user):
        self.client.force_authenticate(user)


def make_friends(a, b):
    from friends.models import Friendship
    x, y = sorted([a, b], key=lambda u: u.id)
    return Friendship.objects.create(user_a=x, user_b=y)


def make_trail(owner, **kwargs):
    """Cria uma atividade futura (padrão: pública, tipo Trilha)."""
    from datetime import timedelta

    from django.utils import timezone

    from trails.models import ActivityType, Trail
    data = {
        'name': 'Pico', 'activity_type': ActivityType.objects.get(slug='trilha'), 'difficulty': 'facil',
        'city': 'Belo Horizonte', 'state': 'MG', 'max_participants': 10,
        'starts_at': timezone.now() + timedelta(days=3), 'created_by': owner,
    }
    data.update(kwargs)
    return Trail.objects.create(**data)
