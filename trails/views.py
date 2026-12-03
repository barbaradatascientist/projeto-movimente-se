from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .models import Enrollment, Trail
from .serializers import (
    EnrollmentSerializer,
    TrackRecordSerializer,
    TrailDetailSerializer,
    TrailSerializer,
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
            Trail.objects.select_related('created_by')
            .annotate(
                active_count=Count(
                    'enrollments', filter=Q(enrollments__status=Enrollment.Status.ACTIVE)
                )
            )
            .order_by('starts_at', 'id')
        )
        params = self.request.query_params

        if params.get('include_past', '').lower() not in ('1', 'true'):
            qs = qs.filter(starts_at__gte=timezone.now())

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


class TrailDetailView(generics.RetrieveAPIView):
    """GET /trails/:id -> detalhe da trilha, com participantes."""

    queryset = Trail.objects.select_related('created_by')
    serializer_class = TrailDetailSerializer


class TrailEnrollView(APIView):
    """
    POST   /trails/:id/enroll -> inscreve o usuário logado
    DELETE /trails/:id/enroll -> cancela a inscrição do usuário logado
    """

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        trail = get_object_or_404(Trail, pk=pk)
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
