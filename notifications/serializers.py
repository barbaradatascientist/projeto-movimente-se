from rest_framework import serializers

from users.services import display_name, user_brief

from .models import Notification

K = Notification.Kind


def _plural(n, one, many):
    return one if n == 1 else many.format(n=n)


def build_text(n):
    """Texto legível do aviso, montado na hora (sempre coerente com os dados atuais)."""
    who = display_name(n.actor) if n.actor_id else 'Alguém'
    d = n.data
    if n.kind == K.FRIEND_REQUEST:
        return f'{who} enviou uma solicitação de amizade.'
    if n.kind == K.FRIEND_ACCEPTED:
        return f'{who} aceitou sua solicitação de amizade.'
    if n.kind == K.FRIEND_DECLINED:
        return f'{who} recusou sua solicitação de amizade.'
    if n.kind == K.ACTIVITY_INVITE:
        return f'{who} convidou você para a atividade "{d.get("trail_name", "")}".'
    if n.kind == K.PRIVATE_MESSAGE:
        return _plural(n.count, f'Nova mensagem de {who}.', f'{{n}} novas mensagens de {who}.')
    if n.kind == K.ACTIVITY_MESSAGE:
        return _plural(n.count, f'Nova mensagem no chat de "{d.get("trail_name", "")}".',
                       '{n} novas mensagens no chat de "' + d.get('trail_name', '') + '".')
    if n.kind == K.POST_TAG:
        return f'{who} marcou você em uma publicação em "{d.get("community_name", "")}".'
    if n.kind == K.POST_LIKE:
        return f'{who} curtiu sua publicação.'
    if n.kind == K.POST_COMMENT:
        return f'{who} comentou sua publicação.'
    if n.kind == K.CHALLENGE_SUGGESTED:
        return f'{who} sugeriu o desafio "{d.get("challenge_name", "")}" em "{d.get("community_name", "")}".'
    if n.kind == K.CHALLENGE_APPROVED:
        return f'Sua sugestão "{d.get("challenge_name", "")}" foi aprovada em "{d.get("community_name", "")}".'
    if n.kind == K.CHALLENGE_REJECTED:
        reason = f' Motivo: {d["reason"]}' if d.get('reason') else ''
        return f'Sua sugestão "{d.get("challenge_name", "")}" não foi aprovada em "{d.get("community_name", "")}".{reason}'
    return 'Nova notificação.'


def build_target(n):
    """Para onde o aviso leva o usuário (o frontend traduz `screen` em uma tela)."""
    d = n.data
    if n.kind in (K.FRIEND_REQUEST, K.FRIEND_ACCEPTED, K.FRIEND_DECLINED):
        return {'screen': 'friends'}
    if n.kind == K.ACTIVITY_INVITE:
        return {'screen': 'trail', 'trail_id': d.get('trail_id')}
    if n.kind == K.PRIVATE_MESSAGE:
        return {'screen': 'conversation', 'conversation_id': d.get('conversation_id')}
    if n.kind == K.ACTIVITY_MESSAGE:
        return {'screen': 'activity_chat', 'trail_id': d.get('trail_id')}
    if n.kind in (K.POST_TAG, K.POST_LIKE, K.POST_COMMENT):
        return {'screen': 'community', 'community_id': d.get('community_id'), 'section': 'feed'}
    return {'screen': 'community', 'community_id': d.get('community_id'), 'section': 'challenges'}


class NotificationSerializer(serializers.ModelSerializer):
    text = serializers.SerializerMethodField()
    target = serializers.SerializerMethodField()
    actor = serializers.SerializerMethodField()
    read = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = ['id', 'kind', 'text', 'target', 'actor', 'count', 'read', 'created_at', 'updated_at']

    def get_text(self, obj):
        return build_text(obj)

    def get_target(self, obj):
        return build_target(obj)

    def get_actor(self, obj):
        return user_brief(obj.actor) if obj.actor_id else None

    def get_read(self, obj):
        return obj.read_at is not None
