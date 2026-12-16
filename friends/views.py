from django.contrib.auth import get_user_model
from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from users.services import user_brief

from . import services
from .models import FriendRequest
from .serializers import FriendRequestSerializer, user_with_relation

User = get_user_model()
IsAuth = [permissions.IsAuthenticated]


class UserSearchView(APIView):
    """GET /users/search?q= -> pessoas pelo nome (parcial) ou e-mail (exato), com a relação de amizade."""
    permission_classes = IsAuth

    def get(self, request):
        found = services.search_users(request.user, request.query_params.get('q', ''))
        return Response([user_with_relation(request.user, u) for u in found])


class UserProfileView(APIView):
    """GET /users/:id -> perfil público mínimo (nome, foto), relação de amizade e se pode conversar."""
    permission_classes = IsAuth

    def get(self, request, pk):
        from chat.services import can_message   # import local: evita dependência circular
        user = get_object_or_404(User, pk=pk, is_active=True)
        data = user_with_relation(request.user, user)
        data['can_message'] = request.user.id != user.id and can_message(request.user, user)
        return Response(data)


class FriendListView(APIView):
    """GET /friends -> meus amigos."""
    permission_classes = IsAuth

    def get(self, request):
        return Response([user_brief(u) for u in services.friends_of(request.user)])


class FriendDetailView(APIView):
    """DELETE /friends/:user_id -> desfaz a amizade."""
    permission_classes = IsAuth

    def delete(self, request, user_id):
        services.unfriend(request.user, user_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class RequestListCreateView(APIView):
    """
    GET  /friends/requests?direction=received|sent -> pendentes (padrão: recebidas)
    POST /friends/requests {"user_id": 3}          -> envia solicitação
    """
    permission_classes = IsAuth

    def get(self, request):
        sent = request.query_params.get('direction') == 'sent'
        qs = FriendRequest.objects.filter(status='pendente').select_related(
            'from_user__profile', 'to_user__profile')
        qs = qs.filter(from_user=request.user) if sent else qs.filter(to_user=request.user)
        return Response(FriendRequestSerializer(qs, many=True).data)

    def post(self, request):
        try:
            to_id = int(request.data.get('user_id'))
        except (TypeError, ValueError):
            raise ValidationError({'user_id': 'Informe o id do usuário.'})
        req = services.send_request(request.user, to_id)
        return Response(FriendRequestSerializer(req).data, status=status.HTTP_201_CREATED)


class RequestActionView(APIView):
    """POST /friends/requests/:id/accept | decline | cancel"""
    permission_classes = IsAuth

    def post(self, request, pk, action):
        if action not in ('accept', 'decline', 'cancel'):
            raise Http404
        if action == 'cancel':
            req = services.cancel(request.user, pk)
        else:
            req = services.respond(request.user, pk, accept=(action == 'accept'))
        return Response(FriendRequestSerializer(req).data)
