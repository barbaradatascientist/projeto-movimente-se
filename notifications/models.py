from django.conf import settings
from django.db import models
from django.db.models import Q

User = settings.AUTH_USER_MODEL


class Notification(models.Model):
    """Aviso para um usuário. O texto e o destino são montados a partir de `kind` + `data`."""

    class Kind(models.TextChoices):
        FRIEND_REQUEST = 'friend_request', 'Solicitação de amizade'
        FRIEND_ACCEPTED = 'friend_accepted', 'Amizade aceita'
        FRIEND_DECLINED = 'friend_declined', 'Amizade recusada'
        ACTIVITY_INVITE = 'activity_invite', 'Convite para atividade'
        PRIVATE_MESSAGE = 'private_message', 'Mensagem privada'
        ACTIVITY_MESSAGE = 'activity_message', 'Mensagem no chat da atividade'
        POST_TAG = 'post_tag', 'Marcação em publicação'
        POST_LIKE = 'post_like', 'Curtida'
        POST_COMMENT = 'post_comment', 'Comentário'
        CHALLENGE_SUGGESTED = 'challenge_suggested', 'Desafio sugerido'
        CHALLENGE_APPROVED = 'challenge_approved', 'Sugestão aprovada'
        CHALLENGE_REJECTED = 'challenge_rejected', 'Sugestão recusada'

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    kind = models.CharField(max_length=30, choices=Kind.choices)
    actor = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    data = models.JSONField(default=dict, blank=True)
    # Identifica a "ação" que gerou o aviso. Enquanto houver um aviso NÃO lido com a mesma chave,
    # não se cria outro (evita duplicados); mensagens apenas incrementam `count`.
    dedupe_key = models.CharField(max_length=80)
    count = models.PositiveIntegerField(default=1)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at', '-id']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'dedupe_key'], condition=Q(read_at__isnull=True),
                name='unique_unread_notification_per_action',
            ),
        ]
