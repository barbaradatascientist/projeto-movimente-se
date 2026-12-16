"""Regras de negócio do módulo de trilhas.

As views só recebem a requisição e devolvem a resposta; tudo o que é regra
(vagas, datas, quem pode o quê) fica aqui, para ser fácil de testar e reaproveitar.
"""
import math
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from communities.models import Membership
from friends import services as friends
from notifications import services as notifications
from notifications.models import Notification

from .models import ActivityInvitation, Enrollment, TrackRecord, Trail

# O chat da atividade fecha sozinho este tempo depois do início (ou antes, se o organizador
# marcar como realizada/cancelada).
CHAT_OPEN_HOURS_AFTER_START = 24


class BusinessRuleError(Exception):
    """Erro de regra de negócio. A view transforma em resposta HTTP."""

    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def visible_trails(user):
    """Atividades que o usuário pode ver: públicas, as das suas comunidades e as que ele criou."""
    if not user or not user.is_authenticated:
        return Trail.objects.filter(visibility=Trail.Visibility.PUBLIC)
    member = Membership.objects.filter(community=OuterRef('community_id'), user=user)
    return Trail.objects.annotate(_is_member=Exists(member)).filter(
        Q(visibility=Trail.Visibility.PUBLIC) | Q(_is_member=True) | Q(created_by=user)
    )


def active_enrollments_count(trail):
    return trail.enrollments.filter(status=Enrollment.Status.ACTIVE).count()


def is_enrolled(trail, user):
    if not user or not user.is_authenticated:
        return False
    return trail.enrollments.filter(user=user, status=Enrollment.Status.ACTIVE).exists()


@transaction.atomic
def enroll(trail, user):
    """Inscreve o usuário. Reativa uma inscrição cancelada, se existir."""
    # Trava a linha da trilha para duas inscrições simultâneas não estourarem as vagas.
    trail = Trail.objects.select_for_update().get(pk=trail.pk)

    if trail.status != Trail.Status.ACTIVE:
        raise BusinessRuleError('Esta atividade foi cancelada ou já foi encerrada.')
    if trail.starts_at <= timezone.now():
        raise BusinessRuleError('Esta trilha já começou ou já aconteceu.')

    enrollment = Enrollment.objects.filter(trail=trail, user=user).first()
    if enrollment and enrollment.status == Enrollment.Status.ACTIVE:
        raise BusinessRuleError('Você já está inscrito nesta trilha.', status_code=409)

    if active_enrollments_count(trail) >= trail.max_participants:
        raise BusinessRuleError('Não há mais vagas nesta trilha.', status_code=409)

    if enrollment:
        enrollment.status = Enrollment.Status.ACTIVE
        enrollment.cancelled_at = None
        enrollment.save(update_fields=['status', 'cancelled_at'])
    else:
        enrollment = Enrollment.objects.create(trail=trail, user=user)
    return enrollment


@transaction.atomic
def cancel_enrollment(trail, user):
    enrollment = Enrollment.objects.filter(
        trail=trail, user=user, status=Enrollment.Status.ACTIVE
    ).first()
    if not enrollment:
        raise BusinessRuleError('Você não está inscrito nesta trilha.', status_code=404)

    if trail.starts_at <= timezone.now():
        raise BusinessRuleError('Não é possível cancelar depois que a trilha começou.')

    enrollment.status = Enrollment.Status.CANCELLED
    enrollment.cancelled_at = timezone.now()
    enrollment.save(update_fields=['status', 'cancelled_at'])
    return enrollment


# ---------------------------------------------------------------------------
# Trajetos (GPS)
# ---------------------------------------------------------------------------

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1, lng1, lat2, lng2):
    """Distância em linha reta entre dois pontos na superfície da Terra."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def path_distance_km(points):
    return sum(
        haversine_km(a['lat'], a['lng'], b['lat'], b['lng'])
        for a, b in zip(points, points[1:])
    )


def create_track(trail, user, points):
    """Registra o trajeto. Só inscritos ativos ou o criador da trilha podem registrar."""
    if not is_enrolled(trail, user) and trail.created_by_id != user.id:
        raise BusinessRuleError(
            'Só participantes inscritos podem registrar trajeto.', status_code=403
        )

    timestamps = [p['timestamp'] for p in points if p.get('timestamp')]
    return TrackRecord.objects.create(
        trail=trail,
        user=user,
        points=[
            {
                'lat': p['lat'],
                'lng': p['lng'],
                'timestamp': p['timestamp'].isoformat() if p.get('timestamp') else None,
            }
            for p in points
        ],
        distance_km=round(path_distance_km(points), 3),
        started_at=min(timestamps) if timestamps else None,
        finished_at=max(timestamps) if timestamps else None,
    )


# ---------------------------------------------------------------------------
# Status da atividade e chat
# ---------------------------------------------------------------------------
def mark_done(trail):
    """O organizador marca a atividade como realizada (só depois que ela começou)."""
    if trail.status != Trail.Status.ACTIVE:
        raise BusinessRuleError('Esta atividade já foi encerrada ou cancelada.', status_code=409)
    if trail.starts_at > timezone.now():
        raise BusinessRuleError('A atividade só pode ser marcada como realizada depois que começar.')
    trail.status = Trail.Status.DONE
    trail.save(update_fields=['status', 'updated_at'])
    return trail


def cancel_trail(trail):
    if trail.status != Trail.Status.ACTIVE:
        raise BusinessRuleError('Esta atividade já foi encerrada ou cancelada.', status_code=409)
    trail.status = Trail.Status.CANCELLED
    trail.save(update_fields=['status', 'updated_at'])
    return trail


def chat_closed_reason(trail):
    """None se o chat está aberto; senão 'cancelada', 'realizada' ou 'encerrada' (tempo esgotado)."""
    if trail.status == Trail.Status.CANCELLED:
        return 'cancelada'
    if trail.status == Trail.Status.DONE:
        return 'realizada'
    if timezone.now() >= trail.starts_at + timedelta(hours=CHAT_OPEN_HOURS_AFTER_START):
        return 'encerrada'
    return None


def can_access_chat(user, trail):
    """Organizador, ou inscrito ativo que ainda pode ver a atividade (membro, se for exclusiva)."""
    if not visible_trails(user).filter(pk=trail.pk).exists():
        return False
    return trail.created_by_id == user.id or is_enrolled(trail, user)


def chat_participants(trail):
    """Organizador + inscritos ativos (usuários)."""
    from django.contrib.auth import get_user_model
    ids = set(trail.enrollments.filter(status=Enrollment.Status.ACTIVE).values_list('user_id', flat=True))
    ids.add(trail.created_by_id)
    return get_user_model().objects.filter(id__in=ids).select_related('profile')


# ---------------------------------------------------------------------------
# Convites
# ---------------------------------------------------------------------------
def _invite_block_reason(trail, inviter, friend, community_member_ids):
    """Por que `friend` não pode ser convidado (None se pode)."""
    if friend.id == trail.created_by_id:
        return 'É o organizador.'
    if is_enrolled(trail, friend):
        return 'Já está inscrito.'
    if trail.visibility == Trail.Visibility.COMMUNITY and friend.id not in community_member_ids:
        return 'Não é membro da comunidade.'
    if ActivityInvitation.objects.filter(trail=trail, inviter=inviter, invitee=friend).exists():
        return 'Já convidado.'
    return None


def invitable_friends(trail, user):
    """Amigos do usuário com a informação de quem pode (ou não) ser convidado."""
    members = set()
    if trail.community_id:
        members = set(Membership.objects.filter(community_id=trail.community_id).values_list('user_id', flat=True))
    rows = []
    for friend in friends.friends_of(user):
        reason = _invite_block_reason(trail, user, friend, members)
        rows.append((friend, reason))
    return rows


def invite_friend(trail, inviter, invitee_id):
    if trail.status != Trail.Status.ACTIVE or trail.starts_at <= timezone.now():
        raise BusinessRuleError('Só é possível convidar para atividades ativas que ainda não começaram.')
    rows = {f.id: reason for f, reason in invitable_friends(trail, inviter)}
    if invitee_id not in rows:
        raise BusinessRuleError('Você só pode convidar pessoas que são suas amigas.', status_code=403)
    reason = rows[invitee_id]
    if reason == 'Já convidado.' or reason == 'Já está inscrito.':
        raise BusinessRuleError(reason, status_code=409)
    if reason:
        raise BusinessRuleError(reason, status_code=403)
    try:
        with transaction.atomic():
            invitation = ActivityInvitation.objects.create(trail=trail, inviter=inviter, invitee_id=invitee_id)
    except IntegrityError:
        raise BusinessRuleError('Já convidado.', status_code=409)
    notifications.notify(
        invitation.invitee, Notification.Kind.ACTIVITY_INVITE, f'invite:{trail.id}:{invitee_id}',
        actor=inviter, data={'trail_id': trail.id, 'trail_name': trail.name})
    return invitation
