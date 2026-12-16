from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from communities.services import share_a_community
from friends.services import are_friends

from .models import Conversation

User = get_user_model()


def _ordered(u1, u2):
    return sorted([u1, u2], key=lambda u: u.id)


def can_message(me, other):
    """Pode conversar: já existe conversa, são amigos, ou dividem uma comunidade."""
    a, b = _ordered(me, other)
    if Conversation.objects.filter(user_a=a, user_b=b).exists():
        return True
    return are_friends(me, other) or share_a_community(me, other)


def open_conversation(me, other_id):
    """Devolve (conversa, criada). Reaproveita a conversa existente entre as duas pessoas."""
    if other_id == me.id:
        raise ValidationError({'user_id': 'Você não pode conversar consigo mesmo.'})
    other = User.objects.filter(pk=other_id, is_active=True).first()
    if other is None:
        raise NotFound('Usuário não encontrado.')
    a, b = _ordered(me, other)
    existing = Conversation.objects.filter(user_a=a, user_b=b).first()
    if existing:
        return existing, False
    # Conversa NOVA só com amigos ou com quem divide uma comunidade (evita mensagens a desconhecidos).
    if not can_message(me, other):
        raise PermissionDenied('Você só pode iniciar conversa com amigos ou membros das suas comunidades.')
    try:
        with transaction.atomic():
            return Conversation.objects.create(user_a=a, user_b=b), True
    except IntegrityError:  # outra requisição criou ao mesmo tempo
        return Conversation.objects.get(user_a=a, user_b=b), False
