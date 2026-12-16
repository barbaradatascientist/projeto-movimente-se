from django.db import transaction
from django.http import Http404
from django.db.models import Count, Exists, OuterRef, Q, Subquery
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from core.errors import Conflict
from friends import services as friends
from notifications import services as notifications
from notifications.models import Notification
from users.services import user_brief

from . import services
from .models import (
    Challenge, ChallengeParticipation, ChallengeSuggestion, Comment, Community, Membership, Post, PostLike,
)
from .serializers import (
    ChallengeDetailSerializer, ChallengeSerializer, CommentSerializer, CommunitySerializer,
    MemberSerializer, PostCreateSerializer, PostSerializer, RoleChangeSerializer, SuggestionSerializer,
)

IsAuth = [permissions.IsAuthenticated]
BODY_PARSERS = [MultiPartParser, FormParser, JSONParser]


# ---------------------------------------------------------------------------
# Comunidades
# ---------------------------------------------------------------------------
class CommunityListCreateView(generics.ListCreateAPIView):
    """
    GET  /communities?search=&mine=true -> pesquisa/lista comunidades
    POST /communities                   -> cria (quem cria vira líder). Aceita multipart (capa).
    """
    serializer_class = CommunitySerializer
    permission_classes = IsAuth
    parser_classes = BODY_PARSERS

    def get_queryset(self):
        qs = services.community_queryset(self.request.user)
        params = self.request.query_params
        if params.get('search'):
            qs = qs.filter(Q(name__icontains=params['search']) | Q(description__icontains=params['search']))
        if params.get('mine', '').lower() in ('1', 'true'):
            qs = qs.filter(my_role__isnull=False)
        return qs

    def perform_create(self, serializer):
        data = serializer.validated_data
        self.created = services.create_community(
            self.request.user, name=data['name'], description=data.get('description', ''),
            cover=data.get('cover'),
        )

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        fresh = services.community_queryset(request.user).get(pk=self.created.pk)
        return Response(self.get_serializer(fresh).data, status=status.HTTP_201_CREATED)


class CommunityDetailView(generics.RetrieveUpdateDestroyAPIView):
    """GET (qualquer logado) · PATCH/DELETE (só o líder)."""
    serializer_class = CommunitySerializer
    permission_classes = IsAuth
    parser_classes = BODY_PARSERS
    http_method_names = ['get', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        return services.community_queryset(self.request.user)

    def check_object_permissions(self, request, obj):
        super().check_object_permissions(request, obj)
        if request.method not in permissions.SAFE_METHODS and obj.my_role != Membership.Role.LEADER:
            raise PermissionDenied('Apenas o líder pode alterar ou excluir a comunidade.')

    def perform_update(self, serializer):
        if 'cover' in serializer.validated_data and serializer.instance.cover:
            serializer.instance.cover.delete(save=False)
        serializer.save()


class JoinCommunityView(APIView):
    """POST /communities/:id/join -> entra como membro."""
    permission_classes = IsAuth

    def post(self, request, pk):
        community = get_object_or_404(Community, pk=pk)
        _, created = Membership.objects.get_or_create(community=community, user=request.user)
        if not created:
            raise Conflict('Você já participa desta comunidade.')
        return Response({'detail': 'Você entrou na comunidade.'}, status=status.HTTP_201_CREATED)


class LeaveCommunityView(APIView):
    """DELETE /communities/:id/membership -> sai da comunidade (o líder não pode sair)."""
    permission_classes = IsAuth

    def delete(self, request, pk):
        community = get_object_or_404(Community, pk=pk)
        membership = services.require_member(community, request.user)
        if membership.role == Membership.Role.LEADER:
            raise ValidationError({'detail': 'O líder não pode sair; exclua a comunidade se quiser encerrá-la.'})
        membership.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MemberListView(generics.ListAPIView):
    """GET /communities/:id/members -> integrantes (só membros veem)."""
    serializer_class = MemberSerializer
    permission_classes = IsAuth
    pagination_class = None

    def get_queryset(self):
        community = get_object_or_404(Community, pk=self.kwargs['pk'])
        services.require_member(community, self.request.user)
        return community.memberships.select_related('user__profile')


class MemberDetailView(APIView):
    """
    PATCH  /communities/:id/members/:user_id {"role": "moderator"|"member"} -> só o líder
    DELETE /communities/:id/members/:user_id -> líder remove um membro
    """
    permission_classes = IsAuth

    def _target(self, request, pk, user_id):
        community = get_object_or_404(Community, pk=pk)
        services.require_roles(community, request.user, [services.LEADER],
                               'Apenas o líder pode gerenciar membros.')
        target = get_object_or_404(Membership, community=community, user_id=user_id)
        if target.role == Membership.Role.LEADER:
            raise ValidationError({'detail': 'O líder não pode ser alterado nem removido.'})
        return target

    def patch(self, request, pk, user_id):
        target = self._target(request, pk, user_id)
        serializer = RoleChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target.role = serializer.validated_data['role']
        target.save(update_fields=['role'])
        return Response(MemberSerializer(target).data)

    def delete(self, request, pk, user_id):
        self._target(request, pk, user_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class TaggableFriendsView(APIView):
    """GET /communities/:id/taggable-friends -> meus amigos que também são membros (podem ser marcados)."""
    permission_classes = IsAuth

    def get(self, request, pk):
        community = get_object_or_404(Community, pk=pk)
        services.require_member(community, request.user)
        member_ids = set(community.memberships.values_list('user_id', flat=True))
        return Response([user_brief(u) for u in friends.friends_of(request.user) if u.id in member_ids])


# ---------------------------------------------------------------------------
# Feed
# ---------------------------------------------------------------------------
def annotated_posts(user):
    author_role = Membership.objects.filter(
        community=OuterRef('community'), user=OuterRef('author')).values('role')[:1]
    liked = PostLike.objects.filter(post=OuterRef('pk'), user=user)
    return (
        Post.objects.select_related('author__profile', 'challenge', 'challenge_entry')
        .prefetch_related('tagged__profile')
        .annotate(
            like_count=Count('likes', distinct=True),
            comment_count=Count('comments', distinct=True),
            liked_by_me=Exists(liked),
            author_role=Subquery(author_role),
        )
        .order_by('-created_at', '-id')  # Meta.ordering é ignorado quando há GROUP BY
    )


class PostListCreateView(generics.ListCreateAPIView):
    """
    GET  /communities/:id/posts -> feed (só membros), mais recentes primeiro
    POST /communities/:id/posts -> publica texto e/ou foto (multipart). Qualquer membro.
          Campos opcionais: `tagged` (ids de amigos membros), `challenge` + `challenge_value`
          (a publicação passa a registrar participação no desafio).
    """
    serializer_class = PostSerializer
    permission_classes = IsAuth
    parser_classes = BODY_PARSERS

    def get_community(self):
        return get_object_or_404(Community, pk=self.kwargs['pk'])

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        membership = services.get_membership(self.get_community(), self.request.user)
        ctx['my_role'] = membership.role if membership else None
        return ctx

    def get_queryset(self):
        community = self.get_community()
        services.require_member(community, self.request.user)
        return annotated_posts(self.request.user).filter(community=community)

    def create(self, request, *args, **kwargs):
        community = self.get_community()
        services.require_member(community, request.user)
        serializer = PostCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        post = services.create_post(community, request.user, serializer.validated_data)
        fresh = annotated_posts(request.user).get(pk=post.pk)
        return Response(self.get_serializer(fresh).data, status=status.HTTP_201_CREATED)


def _post_for_member(request, post_id):
    post = get_object_or_404(Post.objects.select_related('community'), pk=post_id)
    membership = services.require_member(post.community, request.user)
    return post, membership


class PostDeleteView(APIView):
    """DELETE /posts/:id -> o autor ou o líder da comunidade (desfaz o registro no desafio, se houver)."""
    permission_classes = IsAuth

    def delete(self, request, pk):
        post, membership = _post_for_member(request, pk)
        if post.author_id != request.user.id and membership.role != Membership.Role.LEADER:
            raise PermissionDenied('Você só pode excluir suas próprias publicações.')
        if post.image:
            post.image.delete(save=False)
        post.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PostLikeView(APIView):
    """PUT /posts/:id/like curte (idempotente) · DELETE descurte."""
    permission_classes = IsAuth

    def _result(self, post):
        return {'liked': PostLike.objects.filter(post=post, user=self.request.user).exists(),
                'like_count': post.likes.count()}

    def put(self, request, pk):
        post, _ = _post_for_member(request, pk)
        _, created = PostLike.objects.get_or_create(post=post, user=request.user)
        if created:
            notifications.notify(
                post.author, Notification.Kind.POST_LIKE, f'post_like:{post.id}:{request.user.id}',
                actor=request.user, data={'community_id': post.community_id, 'post_id': post.id})
        return Response(self._result(post))

    def delete(self, request, pk):
        post, _ = _post_for_member(request, pk)
        PostLike.objects.filter(post=post, user=request.user).delete()
        return Response(self._result(post))


class CommentListCreateView(generics.ListCreateAPIView):
    """GET/POST /posts/:id/comments -> só texto, só membros."""
    serializer_class = CommentSerializer
    permission_classes = IsAuth
    pagination_class = None
    parser_classes = [JSONParser]  # comentários não aceitam arquivos

    def get_post(self):
        post, membership = _post_for_member(self.request, self.kwargs['pk'])
        self.membership = membership
        return post

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['my_role'] = getattr(self, 'membership', None) and self.membership.role
        return ctx

    def get_queryset(self):
        return self.get_post().comments.select_related('author__profile')

    def perform_create(self, serializer):
        post = self.get_post()
        comment = serializer.save(post=post, author=self.request.user)
        notifications.notify(
            post.author, Notification.Kind.POST_COMMENT, f'post_comment:{comment.id}',
            actor=self.request.user, data={'community_id': post.community_id, 'post_id': post.id})


class CommentDeleteView(APIView):
    """DELETE /comments/:id -> o autor ou o líder."""
    permission_classes = IsAuth

    def delete(self, request, pk):
        comment = get_object_or_404(Comment.objects.select_related('post__community'), pk=pk)
        membership = services.require_member(comment.post.community, request.user)
        if comment.author_id != request.user.id and membership.role != Membership.Role.LEADER:
            raise PermissionDenied('Você só pode excluir seus próprios comentários.')
        comment.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Desafios
# ---------------------------------------------------------------------------
def challenges_qs():
    return (Challenge.objects.select_related('created_by__profile', 'approved_by__profile')
            .annotate(participant_count=Count('participations', distinct=True))
            .order_by('-starts_on', '-id'))


class ChallengeListCreateView(generics.ListCreateAPIView):
    """
    GET  /communities/:id/challenges -> membros veem
    POST /communities/:id/challenges -> só líder ou moderador (membros usam as sugestões)
    """
    serializer_class = ChallengeSerializer
    permission_classes = IsAuth
    pagination_class = None

    def get_community(self):
        return get_object_or_404(Community, pk=self.kwargs['pk'])

    def get_queryset(self):
        community = self.get_community()
        services.require_member(community, self.request.user)
        return challenges_qs().filter(community=community)

    def perform_create(self, serializer):
        community = self.get_community()
        services.require_roles(community, self.request.user, [services.LEADER, services.MODERATOR],
                               'Apenas o líder ou moderadores podem criar desafios. '
                               'Membros podem enviar uma sugestão ao líder.')
        serializer.save(community=community, created_by=self.request.user)


class ChallengeDetailView(generics.RetrieveUpdateDestroyAPIView):
    """GET (membros) · PATCH/DELETE (só o líder)."""
    permission_classes = IsAuth
    http_method_names = ['get', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        return challenges_qs()

    def get_serializer_class(self):
        return ChallengeDetailSerializer if self.request.method == 'GET' else ChallengeSerializer

    def check_object_permissions(self, request, obj):
        super().check_object_permissions(request, obj)
        if request.method in permissions.SAFE_METHODS:
            services.require_member(obj.community, request.user)
        else:
            services.require_roles(obj.community, request.user, [services.LEADER],
                                   'Apenas o líder pode editar ou excluir desafios.')


def _challenge_for_member(request, pk):
    challenge = get_object_or_404(Challenge.objects.select_related('community'), pk=pk)
    services.require_member(challenge.community, request.user)
    return challenge


class ChallengeJoinView(APIView):
    """POST /challenges/:id/join -> membro passa a participar do desafio (também ocorre ao publicar)."""
    permission_classes = IsAuth

    def post(self, request, pk):
        challenge = _challenge_for_member(request, pk)
        if challenge.ends_on < timezone.localdate():
            raise ValidationError({'detail': 'Este desafio já foi encerrado.'})
        _, created = ChallengeParticipation.objects.get_or_create(challenge=challenge, user=request.user)
        if not created:
            raise Conflict('Você já participa deste desafio.')
        return Response({'detail': 'Você entrou no desafio.'}, status=status.HTTP_201_CREATED)


class ChallengePostListView(generics.ListAPIView):
    """GET /challenges/:id/posts -> publicações que registraram participação no desafio."""
    serializer_class = PostSerializer
    permission_classes = IsAuth

    def get_challenge(self):
        return _challenge_for_member(self.request, self.kwargs['pk'])

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        challenge = self.get_challenge()
        ctx['my_role'] = services.get_membership(challenge.community, self.request.user).role
        return ctx

    def get_queryset(self):
        return annotated_posts(self.request.user).filter(challenge=self.get_challenge())


# ---------------------------------------------------------------------------
# Sugestões de desafio (membros sugerem, o líder decide)
# ---------------------------------------------------------------------------
class SuggestionListCreateView(generics.ListCreateAPIView):
    """
    GET  /communities/:id/challenge-suggestions?status= -> o líder vê todas; os demais, só as suas
    POST /communities/:id/challenge-suggestions         -> qualquer membro sugere (fica pendente)
    """
    serializer_class = SuggestionSerializer
    permission_classes = IsAuth
    pagination_class = None

    def get_community(self):
        return get_object_or_404(Community, pk=self.kwargs['pk'])

    def get_queryset(self):
        community = self.get_community()
        membership = services.require_member(community, self.request.user)
        qs = ChallengeSuggestion.objects.filter(community=community).select_related(
            'suggested_by__profile', 'reviewed_by__profile')
        if membership.role != services.LEADER:
            qs = qs.filter(suggested_by=self.request.user)
        wanted = self.request.query_params.get('status')
        if wanted:
            qs = qs.filter(status=wanted)
        return qs

    def perform_create(self, serializer):
        community = self.get_community()
        services.require_member(community, self.request.user)
        suggestion = serializer.save(community=community, suggested_by=self.request.user)
        notifications.notify(
            community.created_by, Notification.Kind.CHALLENGE_SUGGESTED, f'challenge_suggested:{suggestion.id}',
            actor=self.request.user,
            data={'community_id': community.id, 'community_name': community.name,
                  'challenge_name': suggestion.name})


class SuggestionReviewView(APIView):
    """POST /challenge-suggestions/:id/approve | reject {"reason": "..."} -> só o líder."""
    permission_classes = IsAuth

    def post(self, request, pk, action):
        if action not in ('approve', 'reject'):
            raise Http404
        with transaction.atomic():
            suggestion = (ChallengeSuggestion.objects.select_for_update()
                          .select_related('community', 'suggested_by').filter(pk=pk).first())
            if suggestion is None:
                raise Http404
            services.require_roles(suggestion.community, request.user, [services.LEADER],
                                   'Apenas o líder pode aprovar ou recusar sugestões.')
            if suggestion.status != ChallengeSuggestion.Status.PENDING:
                raise Conflict('Esta sugestão já foi avaliada.')
            suggestion.reviewed_by = request.user
            suggestion.reviewed_at = timezone.now()
            if action == 'approve':
                if suggestion.ends_on < timezone.localdate():
                    raise ValidationError(
                        {'detail': 'O período sugerido já terminou. Recuse a sugestão e peça uma nova.'})
                suggestion.challenge = Challenge.objects.create(
                    community=suggestion.community, name=suggestion.name, description=suggestion.description,
                    metric=suggestion.metric, goal=suggestion.goal, starts_on=suggestion.starts_on,
                    ends_on=suggestion.ends_on, created_by=suggestion.suggested_by, approved_by=request.user)
                suggestion.status = ChallengeSuggestion.Status.APPROVED
                kind = Notification.Kind.CHALLENGE_APPROVED
            else:
                reason = str(request.data.get('reason', '')).strip()
                if len(reason) > 300:
                    raise ValidationError({'reason': 'O motivo pode ter no máximo 300 caracteres.'})
                suggestion.reject_reason = reason
                suggestion.status = ChallengeSuggestion.Status.REJECTED
                kind = Notification.Kind.CHALLENGE_REJECTED
            suggestion.save()
        notifications.notify(
            suggestion.suggested_by, kind, f'suggestion_reply:{suggestion.id}', actor=request.user,
            data={'community_id': suggestion.community_id, 'community_name': suggestion.community.name,
                  'challenge_name': suggestion.name, 'reason': suggestion.reject_reason})
        notifications.mark_read(request.user, key=f'challenge_suggested:{suggestion.id}')
        return Response(SuggestionSerializer(suggestion).data)
