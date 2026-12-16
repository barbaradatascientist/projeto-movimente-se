from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from communities.models import Membership
from users.services import user_brief

from .models import ActivityType, Enrollment, Trail
from .serializers import (
    EnrollmentSerializer,
    MyEnrollmentSerializer,
    TrackRecordSerializer,
    TrailDetailSerializer,
    TrailSerializer,
)


def with_organizer_tag(qs):
    """Pré-carrega as comunidades do organizador (tag no card) sem uma consulta por atividade."""
    return qs.select_related('created_by__profile', 'community', 'activity_type').prefetch_related(
        Prefetch('created_by__community_memberships',
                 queryset=Membership.objects.select_related('community'))
    )


def _error(exc: services.BusinessRuleError):
    return Response({'detail': exc.message}, status=exc.status_code)


class TrailListCreateView(generics.ListCreateAPIView):
    """
    GET  /trails  -> lista trilhas (filtros: difficulty, location, city, state, search, include_past)
    POST /trails  -> cria trilha (login obrigatório)
    """

    serializer_class = TrailSerializer

    def get_queryset(self):
        qs = (
            with_organizer_tag(services.visible_trails(self.request.user))
            .annotate(
                active_count=Count(
                    'enrollments', filter=Q(enrollments__status=Enrollment.Status.ACTIVE)
                )
            )
            .order_by('starts_at', 'id')
        )
        params = self.request.query_params

        if params.get('include_past', '').lower() not in ('1', 'true'):
            qs = qs.filter(starts_at__gte=timezone.now(), status=Trail.Status.ACTIVE)
        activity_type = params.get('activity_type')
        if activity_type:
            slugs = [s.strip().lower() for s in activity_type.split(',') if s.strip()]
            known = set(ActivityType.objects.filter(slug__in=slugs).values_list('slug', flat=True))
            if set(slugs) - known:
                raise ValidationError({'activity_type': f'Tipo desconhecido: {", ".join(sorted(set(slugs) - known))}.'})
            qs = qs.filter(activity_type__slug__in=slugs)

        difficulty = params.get('difficulty')
        if difficulty:
            values = [d.strip().lower() for d in difficulty.split(',') if d.strip()]
            invalid = set(values) - set(Trail.Difficulty.values)
            if invalid:
                raise ValidationError({
                    'difficulty': f'Valor inválido: {", ".join(sorted(invalid))}. '
                                  f'Use: {", ".join(Trail.Difficulty.values)}.'
                })
            qs = qs.filter(difficulty__in=values)

        location = params.get('location')
        if location:
            qs = qs.filter(
                Q(city__icontains=location)
                | Q(state__iexact=location)
                | Q(meeting_point__icontains=location)
            )
        if params.get('city'):
            qs = qs.filter(city__iexact=params['city'])
        if params.get('state'):
            qs = qs.filter(state__iexact=params['state'])

        search = params.get('search')
        if search:
            qs = qs.filter(Q(name__icontains=search) | Q(description__icontains=search))

        return qs

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class IsGuideOrReadOnly(permissions.BasePermission):
    """Só o guia (criador) altera ou exclui a trilha."""

    def has_object_permission(self, request, view, obj):
        return request.method in permissions.SAFE_METHODS or obj.created_by_id == request.user.id


class TrailDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /trails/:id -> detalhe (participantes só aparecem para o guia)
    PATCH  /trails/:id -> edita (só o guia)
    DELETE /trails/:id -> exclui (só o guia)
    """

    permission_classes = [permissions.IsAuthenticatedOrReadOnly, IsGuideOrReadOnly]
    http_method_names = ['get', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        # Atividade exclusiva de comunidade responde 404 para quem não pode vê-la.
        return with_organizer_tag(services.visible_trails(self.request.user))

    def get_serializer_class(self):
        if self.request.method == 'GET':
            return TrailDetailSerializer
        return TrailSerializer


class MyTrailsView(generics.ListAPIView):
    """GET /me/trails -> trilhas criadas pelo usuário logado (Painel do Guia)."""

    serializer_class = TrailSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return (
            with_organizer_tag(Trail.objects.filter(created_by=self.request.user))
            .annotate(active_count=Count(
                'enrollments', filter=Q(enrollments__status=Enrollment.Status.ACTIVE)))
            .order_by('-starts_at')
        )


class MyEnrollmentsView(generics.ListAPIView):
    """GET /me/enrollments -> inscrições do usuário logado (ativas e canceladas)."""

    serializer_class = MyEnrollmentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return (
            Enrollment.objects.filter(user=self.request.user)
            .select_related('trail__created_by__profile', 'trail__community', 'trail__activity_type')
            .prefetch_related(Prefetch('trail__created_by__community_memberships',
                                       queryset=Membership.objects.select_related('community')))
            .order_by('trail__starts_at')
        )


class TrailEnrollView(APIView):
    """
    POST   /trails/:id/enroll -> inscreve o usuário logado
    DELETE /trails/:id/enroll -> cancela a inscrição do usuário logado
    """

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        # Só inscreve em atividade que o usuário pode ver (exclusivas exigem ser da comunidade).
        trail = get_object_or_404(services.visible_trails(request.user), pk=pk)
        try:
            enrollment = services.enroll(trail, request.user)
        except services.BusinessRuleError as exc:
            return _error(exc)
        return Response(EnrollmentSerializer(enrollment).data, status=status.HTTP_201_CREATED)

    def delete(self, request, pk):
        trail = get_object_or_404(Trail, pk=pk)
        try:
            services.cancel_enrollment(trail, request.user)
        except services.BusinessRuleError as exc:
            return _error(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class TrailTrackListCreateView(generics.ListCreateAPIView):
    """
    GET  /trails/:id/tracks -> trajetos do usuário logado nesta trilha
    POST /trails/:id/tracks -> registra um trajeto (lista de pontos GPS)

    Trajeto GPS é dado pessoal (localização): cada usuário só vê os próprios.
    """

    serializer_class = TrackRecordSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_trail(self):
        return get_object_or_404(Trail, pk=self.kwargs['pk'])

    def get_queryset(self):
        return self.get_trail().tracks.filter(user=self.request.user).select_related('user')

    def create(self, request, *args, **kwargs):
        trail = self.get_trail()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            track = services.create_track(
                trail, request.user, serializer.validated_data['points']
            )
        except services.BusinessRuleError as exc:
            return _error(exc)
        return Response(self.get_serializer(track).data, status=status.HTTP_201_CREATED)


class ActivityTypeListView(generics.ListAPIView):
    """GET /activity-types -> categorias disponíveis (público)."""
    permission_classes = [permissions.AllowAny]
    pagination_class = None
    queryset = ActivityType.objects.filter(active=True)

    def list(self, request, *args, **kwargs):
        return Response([{'slug': t.slug, 'name': t.name, 'is_other': t.is_other} for t in self.get_queryset()])


class FilterOptionsView(APIView):
    """GET /trails/filter-options -> cidades/UFs/tipos que existem de verdade nas atividades que o usuário vê."""
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        qs = services.visible_trails(request.user).filter(
            starts_at__gte=timezone.now(), status=Trail.Status.ACTIVE)
        pairs = sorted(set(qs.values_list('state', 'city')))
        used_types = set(qs.values_list('activity_type__slug', flat=True))
        return Response({
            'states': sorted({s for s, _ in pairs}),
            'cities': [{'state': s, 'city': c} for s, c in pairs],
            'activity_types': [{'slug': t.slug, 'name': t.name} for t in ActivityType.objects.filter(active=True)],
            'used_activity_types': sorted(used_types),
        })


class _GuideActionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        trail = get_object_or_404(services.visible_trails(request.user), pk=pk)
        if trail.created_by_id != request.user.id:
            raise PermissionDenied('Apenas o organizador pode fazer isso.')
        try:
            self.action(trail)
        except services.BusinessRuleError as exc:
            return _error(exc)
        return Response(TrailSerializer(trail, context={'request': request}).data)


class TrailCompleteView(_GuideActionView):
    """POST /trails/:id/complete -> organizador marca como realizada (fecha o chat)."""
    action = staticmethod(services.mark_done)


class TrailCancelView(_GuideActionView):
    """POST /trails/:id/cancel -> organizador cancela a atividade (fecha o chat, mantém o histórico)."""
    action = staticmethod(services.cancel_trail)


class InvitableFriendsView(APIView):
    """GET /trails/:id/invitable-friends -> meus amigos, com quem pode (ou não) ser convidado."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        trail = get_object_or_404(services.visible_trails(request.user), pk=pk)
        return Response([
            {**user_brief(f), 'can_invite': reason is None, 'reason': reason}
            for f, reason in services.invitable_friends(trail, request.user)
        ])


class InvitationCreateView(APIView):
    """POST /trails/:id/invitations {"user_id": 3} -> convida um amigo (não inscreve ninguém)."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        trail = get_object_or_404(services.visible_trails(request.user), pk=pk)
        try:
            invitee_id = int(request.data.get('user_id'))
        except (TypeError, ValueError):
            raise ValidationError({'user_id': 'Informe o id do usuário.'})
        try:
            services.invite_friend(trail, request.user, invitee_id)
        except services.BusinessRuleError as exc:
            return _error(exc)
        return Response({'detail': 'Convite enviado.'}, status=status.HTTP_201_CREATED)
