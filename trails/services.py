"""Regras de negócio do módulo de trilhas.

As views só recebem a requisição e devolvem a resposta; tudo o que é regra
(vagas, datas, quem pode o quê) fica aqui, para ser fácil de testar e reaproveitar.
"""
import math

from django.db import transaction
from django.utils import timezone

from .models import Enrollment, TrackRecord, Trail


class BusinessRuleError(Exception):
    """Erro de regra de negócio. A view transforma em resposta HTTP."""

    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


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
