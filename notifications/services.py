from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from .models import Notification


def notify(user, kind, key, actor=None, data=None, aggregate=False):
    """Cria um aviso sem duplicar.

    - Nunca avisa a própria pessoa que fez a ação.
    - Se já existe um aviso NÃO lido com a mesma `key`, não cria outro: com `aggregate=True`
      incrementa o contador (várias mensagens seguidas = um aviso "N novas mensagens").
    """
    if actor is not None and actor.id == user.id:
        return None
    existing = Notification.objects.filter(user=user, dedupe_key=key, read_at__isnull=True)
    if existing.exists():
        if aggregate:
            existing.update(count=F('count') + 1, actor=actor, updated_at=timezone.now())
        return existing.first()
    try:
        with transaction.atomic():
            return Notification.objects.create(
                user=user, kind=kind, actor=actor, data=data or {}, dedupe_key=key)
    except IntegrityError:  # outra requisição criou ao mesmo tempo
        return Notification.objects.filter(user=user, dedupe_key=key, read_at__isnull=True).first()


def mark_read(user, key=None, notification_id=None):
    qs = Notification.objects.filter(user=user, read_at__isnull=True)
    if key is not None:
        qs = qs.filter(dedupe_key=key)
    if notification_id is not None:
        qs = qs.filter(pk=notification_id)
    return qs.update(read_at=timezone.now())


def unread_count(user):
    return Notification.objects.filter(user=user, read_at__isnull=True).count()
