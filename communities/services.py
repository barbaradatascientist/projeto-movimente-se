"""Regras de acesso e consultas das comunidades. As views só chamam estas funções."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, OuterRef, Subquery
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from core.errors import Conflict
from friends import services as friends
from notifications import services as notifications
from notifications.models import Notification

from . import progress
from .models import (
    Challenge, ChallengeEntry, ChallengeParticipation, Community, Membership, Post,
)

User = get_user_model()

LEADER = Membership.Role.LEADER
MODERATOR = Membership.Role.MODERATOR


def community_queryset(user):
    """Comunidades com contagem de membros e o papel do usuário logado (my_role)."""
    my_role = Membership.objects.filter(community=OuterRef('pk'), user=user).values('role')[:1]
    return (
        Community.objects.select_related('created_by__profile')
        .annotate(member_count=Count('memberships', distinct=True), my_role=Subquery(my_role))
        .order_by('name')
    )


def get_membership(community, user):
    return Membership.objects.filter(community=community, user=user).first()


def require_member(community, user):
    membership = get_membership(community, user)
    if membership is None:
        raise PermissionDenied('Apenas membros da comunidade podem fazer isso.')
    return membership


def require_roles(community, user, roles, message):
    membership = require_member(community, user)
    if membership.role not in roles:
        raise PermissionDenied(message)
    return membership


def is_leader(community, user):
    return Membership.objects.filter(community=community, user=user, role=LEADER).exists()


def share_a_community(user_a, user_b):
    mine = Membership.objects.filter(user=user_a).values('community_id')
    return Membership.objects.filter(user=user_b, community_id__in=mine).exists()


def create_community(user, **data):
    """Cria a comunidade e já registra o criador como líder (na mesma transação)."""
    with transaction.atomic():
        community = Community.objects.create(created_by=user, **data)
        Membership.objects.create(community=community, user=user, role=LEADER)
    return community


# ---------------------------------------------------------------------------
# Publicações: marcações e registro de desafio
# ---------------------------------------------------------------------------
def resolve_tags(community, author, ids):
    """Valida as pessoas marcadas: precisam ser amigas do autor E membros desta comunidade."""
    if not ids:
        return []
    allowed = friends.friend_ids(author) & set(
        Membership.objects.filter(community=community).values_list('user_id', flat=True))
    invalid = [i for i in ids if i not in allowed]
    if invalid:
        raise ValidationError({'tagged': 'Você só pode marcar amigos que também são membros desta comunidade.'})
    return list(User.objects.filter(id__in=ids).select_related('profile'))


def prepare_challenge_record(community, user, challenge_id, raw_value):
    """Confere se a publicação pode registrar participação no desafio. Devolve (desafio, valor)."""
    challenge = Challenge.objects.filter(pk=challenge_id, community=community).first()
    if challenge is None:
        raise ValidationError({'challenge': 'Desafio não encontrado nesta comunidade.'})
    state = progress.status_for(challenge)
    if state == 'agendado':
        raise ValidationError({'challenge': 'Este desafio ainda não começou.'})
    if state == 'encerrado':
        raise ValidationError({'challenge': 'Este desafio já foi encerrado.'})
    try:
        value = progress.validate_value(challenge, raw_value)
    except ValueError as exc:
        raise ValidationError({'challenge_value': str(exc)})
    # Proteção contra clique duplo / reenvio: mesmo valor, mesma pessoa, nos últimos 2 minutos.
    recent = timezone.now() - timedelta(minutes=2)
    if ChallengeEntry.objects.filter(challenge=challenge, user=user, value=value, created_at__gte=recent).exists():
        raise Conflict('Você acabou de registrar este mesmo valor. Aguarde um pouco antes de repetir.')
    return challenge, value


def create_post(community, author, data):
    """Cria a publicação (e, se houver desafio, a participação) em uma única transação."""
    tagged = resolve_tags(community, author, data['tagged'])
    challenge = value = None
    if data.get('challenge'):
        challenge, value = prepare_challenge_record(community, author, data['challenge'], data['challenge_value'])
    with transaction.atomic():
        post = Post.objects.create(
            community=community, author=author, text=data['text'], image=data.get('image'),
            challenge=challenge)
        post.tagged.set(tagged)
        if challenge:
            ChallengeParticipation.objects.get_or_create(challenge=challenge, user=author)
            ChallengeEntry.objects.create(
                challenge=challenge, user=author, value=value, date=timezone.localdate(), post=post)
    for person in tagged:
        notifications.notify(
            person, Notification.Kind.POST_TAG, f'post_tag:{post.id}', actor=author,
            data={'community_id': community.id, 'community_name': community.name, 'post_id': post.id})
    return post
