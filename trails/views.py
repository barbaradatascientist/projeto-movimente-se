from django.db.models import Count, Q
from django.utils import timezone
from rest_framework import generics
from rest_framework.exceptions import ValidationError

from .models import Enrollment, Trail
from .serializers import (
    TrailDetailSerializer,
    TrailSerializer,
)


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
