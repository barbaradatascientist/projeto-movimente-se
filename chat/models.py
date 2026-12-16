from django.conf import settings
from django.db import models
from django.db.models import F, Q

User = settings.AUTH_USER_MODEL


class Conversation(models.Model):
    """Conversa privada entre exatamente duas pessoas.

    O par é sempre guardado em ordem (user_a < user_b) e é único: assim não existem duas
    conversas entre as mesmas pessoas, não importa quem iniciou.
    """
    user_a = models.ForeignKey(User, on_delete=models.CASCADE, related_name='conversations_as_a')
    user_b = models.ForeignKey(User, on_delete=models.CASCADE, related_name='conversations_as_b')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user_a', 'user_b'], name='unique_conversation_pair'),
            models.CheckConstraint(condition=Q(user_a__lt=F('user_b')), name='conversation_pair_ordered'),
        ]

    def other_user(self, user):
        return self.user_b if self.user_a_id == user.id else self.user_a

    def has_participant(self, user):
        return user.id in (self.user_a_id, self.user_b_id)


class Message(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name='messages')
    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sent_messages')
    text = models.CharField(max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']


class ActivityMessage(models.Model):
    """Mensagem no chat de uma atividade (organizador + inscritos). O histórico nunca é apagado
    ao encerrar a atividade: só deixa de aceitar novas mensagens."""
    trail = models.ForeignKey('trails.Trail', on_delete=models.CASCADE, related_name='chat_messages')
    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name='activity_messages')
    text = models.CharField(max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']
