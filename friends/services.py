"""Regras de amizade. As views só chamam estas funções."""
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from notifications import services as notifications
from notifications.models import Notification

from .models import FriendRequest, Friendship

User = get_user_model()


class Conflict(ValidationError):
    status_code = 409


def _pair(u1, u2):
    return (u1, u2) if u1.id < u2.id else (u2, u1)


def are_friends(u1, u2):
    if u1.id == u2.id:
        return False
    a, b = _pair(u1, u2)
    return Friendship.objects.filter(user_a=a, user_b=b).exists()


def friend_ids(user):
    """Ids dos amigos do usuário."""
    rows = Friendship.objects.filter(Q(user_a=user) | Q(user_b=user)).values_list('user_a_id', 'user_b_id')
    return {b if a == user.id else a for a, b in rows}


def friends_of(user):
    ids = friend_ids(user)
    return User.objects.filter(id__in=ids, is_active=True).select_related('profile').order_by('first_name', 'id')


def relation(user, other):
    """Relação entre `user` e `other`: self | friend | request_sent | request_received | none."""
    if user.id == other.id:
        return 'self', None
    if are_friends(user, other):
        return 'friend', None
    sent = FriendRequest.objects.filter(from_user=user, to_user=other, status='pendente').first()
    if sent:
        return 'request_sent', sent.id
    received = FriendRequest.objects.filter(from_user=other, to_user=user, status='pendente').first()
    if received:
        return 'request_received', received.id
    return 'none', None


def send_request(from_user, to_id):
    if to_id == from_user.id:
        raise ValidationError({'user_id': 'Você não pode enviar solicitação para si mesmo.'})
    to_user = User.objects.filter(pk=to_id, is_active=True).first()
    if to_user is None:
        raise NotFound('Usuário não encontrado.')
    rel, _ = relation(from_user, to_user)
    if rel == 'friend':
        raise Conflict({'detail': 'Vocês já são amigos.'})
    if rel == 'request_sent':
        raise Conflict({'detail': 'Você já enviou uma solicitação para esta pessoa.'})
    if rel == 'request_received':
        raise Conflict({'detail': 'Esta pessoa já enviou uma solicitação para você; aceite-a.'})
    try:
        with transaction.atomic():
            req = FriendRequest.objects.create(from_user=from_user, to_user=to_user)
    except IntegrityError:
        raise Conflict({'detail': 'Você já enviou uma solicitação para esta pessoa.'})
    notifications.notify(to_user, Notification.Kind.FRIEND_REQUEST, f'friend_request:{req.id}', actor=from_user)
    return req


def _pending_for_update(request_id):
    req = FriendRequest.objects.select_for_update().filter(pk=request_id).first()
    if req is None:
        raise NotFound('Solicitação não encontrada.')
    return req


@transaction.atomic
def respond(user, request_id, accept):
    """O destinatário aceita ou recusa."""
    req = _pending_for_update(request_id)
    if req.to_user_id != user.id:
        raise NotFound('Solicitação não encontrada.')   # não revela solicitações alheias
    if req.status != FriendRequest.Status.PENDING:
        raise Conflict({'detail': 'Esta solicitação já foi respondida.'})
    req.status = FriendRequest.Status.ACCEPTED if accept else FriendRequest.Status.DECLINED
    req.responded_at = timezone.now()
    req.save(update_fields=['status', 'responded_at'])
    if accept:
        a, b = _pair(req.from_user, req.to_user)
        Friendship.objects.get_or_create(user_a=a, user_b=b)
    kind = Notification.Kind.FRIEND_ACCEPTED if accept else Notification.Kind.FRIEND_DECLINED
    notifications.notify(req.from_user, kind, f'friend_reply:{req.id}', actor=user)
    notifications.mark_read(user, key=f'friend_request:{req.id}')
    return req


@transaction.atomic
def cancel(user, request_id):
    """O remetente desiste de uma solicitação pendente."""
    req = _pending_for_update(request_id)
    if req.from_user_id != user.id:
        raise NotFound('Solicitação não encontrada.')
    if req.status != FriendRequest.Status.PENDING:
        raise Conflict({'detail': 'Esta solicitação já foi respondida.'})
    req.status = FriendRequest.Status.CANCELLED
    req.responded_at = timezone.now()
    req.save(update_fields=['status', 'responded_at'])
    notifications.mark_read(req.to_user, key=f'friend_request:{req.id}')
    return req


def unfriend(user, other_id):
    other = User.objects.filter(pk=other_id).first()
    if other is None or not are_friends(user, other):
        raise NotFound('Amizade não encontrada.')
    a, b = _pair(user, other)
    Friendship.objects.filter(user_a=a, user_b=b).delete()


def search_users(user, query):
    """Busca por nome (parcial) ou e-mail (exato — evita descobrir e-mails por tentativa)."""
    query = query.strip()
    if len(query) < 2:
        raise ValidationError({'q': 'Digite pelo menos 2 caracteres.'})
    return (
        User.objects.filter(is_active=True)
        .filter(Q(first_name__icontains=query) | Q(email__iexact=query) | Q(username__iexact=query))
        .exclude(pk=user.pk).select_related('profile').order_by('first_name', 'id')[:20]
    )
