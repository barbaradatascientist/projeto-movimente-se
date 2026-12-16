from django.conf import settings
from django.db import models
from django.db.models import F, Q

User = settings.AUTH_USER_MODEL


class FriendRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pendente', 'Pendente'
        ACCEPTED = 'aceita', 'Aceita'
        DECLINED = 'recusada', 'Recusada'
        CANCELLED = 'cancelada', 'Cancelada'

    from_user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='friend_requests_sent')
    to_user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='friend_requests_received')
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [
            # Só uma solicitação pendente por par (no mesmo sentido).
            models.UniqueConstraint(fields=['from_user', 'to_user'], condition=Q(status='pendente'),
                                    name='unique_pending_friend_request'),
            models.CheckConstraint(condition=~Q(from_user=F('to_user')), name='no_self_friend_request'),
        ]


class Friendship(models.Model):
    """Amizade entre duas pessoas. O par é guardado em ordem (user_a < user_b): uma linha por amizade."""
    user_a = models.ForeignKey(User, on_delete=models.CASCADE, related_name='friendships_as_a')
    user_b = models.ForeignKey(User, on_delete=models.CASCADE, related_name='friendships_as_b')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user_a', 'user_b'], name='unique_friendship_pair'),
            models.CheckConstraint(condition=Q(user_a__lt=F('user_b')), name='friendship_pair_ordered'),
        ]
