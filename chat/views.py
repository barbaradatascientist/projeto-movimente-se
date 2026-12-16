from django.db.models import Exists, Max, OuterRef, Q
from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from core.errors import Conflict
from notifications import services as notifications
from notifications.models import Notification
from trails import services as trail_services
from trails.models import Enrollment, Trail
from users.services import user_brief

from . import services
from .models import ActivityMessage, Conversation, Message
from .serializers import ActivityMessageSerializer, ConversationSerializer, MessageSerializer

IsAuth = [permissions.IsAuthenticated]
PAGE = 100


def _read_messages(request, qs, serializer_class):
    """Histórico (últimas 100) ou, com ?after=<id>, só as mensagens novas."""
    after = request.query_params.get('after')
    if after:
        try:
            msgs = list(qs.filter(id__gt=int(after))[:PAGE])
        except ValueError:
            raise ValidationError({'after': 'Valor inválido.'})
    else:
        msgs = list(reversed(list(qs.order_by('-id')[:PAGE])))
    return Response(serializer_class(msgs, many=True, context={'request': request}).data)


# ---------------------------------------------------------------------------
# Conversas individuais
# ---------------------------------------------------------------------------
class ConversationListCreateView(APIView):
    """
    GET  /chat/conversations                -> minhas conversas (mais recentes primeiro)
    POST /chat/conversations {"user_id": 3} -> abre (ou reaproveita) a conversa com essa pessoa
    """
    permission_classes = IsAuth

    def get(self, request):
        convs = (
            Conversation.objects.filter(Q(user_a=request.user) | Q(user_b=request.user))
            .select_related('user_a__profile', 'user_b__profile')
            .annotate(last_at=Max('messages__created_at'))
            .order_by('-last_at', '-created_at')
        )
        return Response(ConversationSerializer(convs, many=True, context={'request': request}).data)

    def post(self, request):
        try:
            other_id = int(request.data.get('user_id'))
        except (TypeError, ValueError):
            raise ValidationError({'user_id': 'Informe o id do usuário.'})
        conv, created = services.open_conversation(request.user, other_id)
        data = ConversationSerializer(conv, context={'request': request}).data
        return Response(data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


def _my_conversation(request, pk):
    # 404 (e não 403) para quem não participa: não revela que a conversa existe.
    conv = Conversation.objects.filter(pk=pk).select_related('user_a__profile', 'user_b__profile').first()
    if conv is None or not conv.has_participant(request.user):
        raise NotFound('Conversa não encontrada.')
    return conv


class MessageListCreateView(APIView):
    """
    GET  /chat/conversations/:id/messages?after=<id> -> histórico (últimas 100) ou só as novas
    POST /chat/conversations/:id/messages {"text": "..."} -> envia
    """
    permission_classes = IsAuth

    def get(self, request, pk):
        conv = _my_conversation(request, pk)
        if not request.query_params.get('after'):
            notifications.mark_read(request.user, key=f'pm:{conv.id}')   # abriu a conversa = leu
        return _read_messages(request, conv.messages.select_related('sender__profile'), MessageSerializer)

    def post(self, request, pk):
        conv = _my_conversation(request, pk)
        serializer = MessageSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        msg = serializer.save(conversation=conv, sender=request.user)
        notifications.notify(
            conv.other_user(request.user), Notification.Kind.PRIVATE_MESSAGE, f'pm:{conv.id}',
            actor=request.user, data={'conversation_id': conv.id}, aggregate=True)
        return Response(MessageSerializer(msg, context={'request': request}).data,
                        status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------------------
# Chat das atividades
# ---------------------------------------------------------------------------
def _chat_trail(request, trail_id):
    """Atividade cujo chat o usuário pode usar (organizador ou inscrito com acesso). Senão, 404."""
    trail = Trail.objects.select_related('activity_type', 'community', 'created_by').filter(pk=trail_id).first()
    if trail is None or not trail_services.can_access_chat(request.user, trail):
        raise NotFound('Chat não encontrado.')
    return trail


def _trail_brief(trail):
    reason = trail_services.chat_closed_reason(trail)
    return {
        'id': trail.id, 'name': trail.name, 'starts_at': trail.starts_at, 'status': trail.status,
        'activity_label': (trail.custom_type_name if trail.activity_type.is_other and trail.custom_type_name
                           else trail.activity_type.name),
        'visibility': trail.visibility, 'community_name': trail.community.name if trail.community_id else None,
        'closed': reason is not None, 'closed_reason': reason,
    }


class ActivityChatListView(APIView):
    """GET /chat/activities -> chats das atividades em que sou organizador ou inscrito (abertos e encerrados)."""
    permission_classes = IsAuth

    def get(self, request):
        enrolled = Enrollment.objects.filter(trail=OuterRef('pk'), user=request.user,
                                             status=Enrollment.Status.ACTIVE)
        trails = (
            trail_services.visible_trails(request.user)
            .filter(Q(created_by=request.user) | Exists(enrolled))
            .select_related('activity_type', 'community')
            .annotate(last_at=Max('chat_messages__created_at'))
        )
        rows = []
        for trail in trails.order_by('-starts_at')[:100]:
            last = trail.chat_messages.select_related('sender').order_by('-id').first()
            rows.append({
                **_trail_brief(trail),
                'last_message': None if last is None else {
                    'text': last.text, 'sender': user_brief(last.sender), 'created_at': last.created_at},
            })
        rows.sort(key=lambda r: (r['closed'], -(r['last_message']['created_at'].timestamp() if r['last_message'] else 0)))
        return Response(rows)


class ActivityChatInfoView(APIView):
    """GET /chat/activities/:trail_id -> informações da atividade e participantes do chat."""
    permission_classes = IsAuth

    def get(self, request, trail_id):
        trail = _chat_trail(request, trail_id)
        return Response({
            **_trail_brief(trail),
            'description': trail.description, 'city': trail.city, 'state': trail.state,
            'meeting_point': trail.meeting_point, 'max_participants': trail.max_participants,
            'participants': [
                {**user_brief(u), 'is_organizer': u.id == trail.created_by_id}
                for u in trail_services.chat_participants(trail)
            ],
        })


class ActivityMessageListCreateView(APIView):
    """
    GET  /chat/activities/:trail_id/messages?after=<id> -> histórico (continua disponível após o encerramento)
    POST /chat/activities/:trail_id/messages            -> envia (409 se o chat estiver encerrado)
    """
    permission_classes = IsAuth

    def get(self, request, trail_id):
        trail = _chat_trail(request, trail_id)
        if not request.query_params.get('after'):
            notifications.mark_read(request.user, key=f'am:{trail.id}')
        return _read_messages(request, trail.chat_messages.select_related('sender__profile'),
                              ActivityMessageSerializer)

    def post(self, request, trail_id):
        trail = _chat_trail(request, trail_id)
        reason = trail_services.chat_closed_reason(trail)
        if reason:
            raise Conflict(f'Este chat foi encerrado (atividade {reason}). O histórico continua disponível.')
        serializer = ActivityMessageSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        msg = serializer.save(trail=trail, sender=request.user)
        for person in trail_services.chat_participants(trail):
            notifications.notify(
                person, Notification.Kind.ACTIVITY_MESSAGE, f'am:{trail.id}', actor=request.user,
                data={'trail_id': trail.id, 'trail_name': trail.name}, aggregate=True)
        return Response(ActivityMessageSerializer(msg, context={'request': request}).data,
                        status=status.HTTP_201_CREATED)
