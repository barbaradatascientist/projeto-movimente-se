"""Cálculo do progresso nos desafios.

Cada tipo de meta (metric) é uma função registrada em METRICS. Para criar um novo formato de
desafio: (1) escreva a função `auto_xxx(user, challenge, start, end)`; (2) registre em METRICS;
(3) adicione a opção em `Challenge.Metric`. Registros manuais (ChallengeEntry) valem para todos.
"""
import re
import unicodedata
from datetime import datetime, time, timedelta
from decimal import Decimal, InvalidOperation

from django.db.models import Q, Sum
from django.utils import timezone

from trails.models import Enrollment, TrackRecord

ZERO = Decimal('0')


def _window(challenge):
    """Início (inclusive) e fim (exclusivo) do desafio, como datas-hora no fuso local."""
    tz = timezone.get_current_timezone()
    start = timezone.make_aware(datetime.combine(challenge.starts_on, time.min), tz)
    end = timezone.make_aware(datetime.combine(challenge.ends_on + timedelta(days=1), time.min), tz)
    return start, end


def _tracks_in_window(user, start, end):
    """Trajetos GPS do usuário cuja data (início do trajeto, ou envio se não houver) está na janela."""
    return TrackRecord.objects.filter(user=user).filter(
        Q(started_at__gte=start, started_at__lt=end)
        | Q(started_at__isnull=True, created_at__gte=start, created_at__lt=end)
    )


def auto_distance(user, challenge, start, end):
    total = _tracks_in_window(user, start, end).aggregate(t=Sum('distance_km'))['t']
    return Decimal(total or 0)


def auto_hours(user, challenge, start, end):
    seconds = 0
    for track in _tracks_in_window(user, start, end).exclude(started_at=None).exclude(finished_at=None):
        seconds += max((track.finished_at - track.started_at).total_seconds(), 0)
    return Decimal(seconds) / Decimal(3600)


def auto_activities(user, challenge, start, end):
    """Atividades já realizadas (inscrição ativa em trilha que já aconteceu) dentro da janela."""
    return Decimal(Enrollment.objects.filter(
        user=user, status=Enrollment.Status.ACTIVE,
        trail__starts_at__gte=start, trail__starts_at__lt=min(end, timezone.now()),
    ).count())


# `max`: maior valor aceito em UM registro (evita números absurdos); `integer`: só valores inteiros.
METRICS = {
    'distance_km': {'unit': 'km', 'auto': auto_distance, 'max': Decimal('500'), 'integer': False},
    'activity_count': {'unit': 'atividades', 'auto': auto_activities, 'max': Decimal('20'), 'integer': True},
    'hours': {'unit': 'horas', 'auto': auto_hours, 'max': Decimal('24'), 'integer': False},
}


def validate_value(challenge, raw):
    """Valida o valor realizado conforme a unidade do desafio. Devolve Decimal ou levanta ValueError."""
    unit = METRICS[challenge.metric]['unit']
    try:
        value = Decimal(str(raw).replace(',', '.'))
    except (InvalidOperation, ValueError):
        raise ValueError('Informe um número válido.')
    if not value.is_finite() or value <= 0:
        raise ValueError(f'O valor deve ser maior que zero ({unit}).')
    rule = METRICS[challenge.metric]
    if rule['integer'] and value != value.to_integral_value():
        raise ValueError(f'Para {unit}, informe um número inteiro.')
    if value > rule['max']:
        raise ValueError(f'O valor máximo por registro é {rule["max"].normalize():f} {unit}.')
    return value.quantize(Decimal('0.01'))


def hashtag(challenge):
    """Identificação visual do desafio (ex.: '30 km de trilhas' -> #30KmDeTrilhas)."""
    ascii_name = unicodedata.normalize('NFKD', challenge.name).encode('ascii', 'ignore').decode()
    words = re.findall(r'[A-Za-z0-9]+', ascii_name)
    return '#' + (''.join(w.capitalize() for w in words)[:30] or 'Desafio')


def unit_for(challenge):
    return METRICS[challenge.metric]['unit']


def progress_for(user, challenge):
    """Progresso do usuário = registros automáticos da plataforma + registros manuais."""
    start, end = _window(challenge)
    auto = METRICS[challenge.metric]['auto'](user, challenge, start, end)
    manual = challenge.entries.filter(user=user).aggregate(t=Sum('value'))['t'] or ZERO
    return (auto + manual).quantize(Decimal('0.01'))


def percent(progress, goal):
    if not goal:
        return 0
    return min(int(progress / goal * 100), 100)


def status_for(challenge, today=None):
    today = today or timezone.localdate()
    if today < challenge.starts_on:
        return 'agendado'
    if today > challenge.ends_on:
        return 'encerrado'
    return 'em_andamento'
