from django.conf import settings
from django.db import models

from core.images import avatar_path


class Profile(models.Model):
    """Dados extras do usuário (hoje, só a foto). Criado sob demanda para contas já existentes."""
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='profile'
    )
    avatar = models.ImageField(upload_to=avatar_path, null=True, blank=True)

    def __str__(self):
        return f'Perfil de {self.user}'
