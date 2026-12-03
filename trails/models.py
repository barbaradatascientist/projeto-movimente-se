from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Trail(models.Model):
    """Uma trilha (evento) marcada para ser feita em grupo."""

    class Difficulty(models.TextChoices):
        EASY = 'facil', 'Fácil'
        MODERATE = 'moderada', 'Moderada'
        HARD = 'dificil', 'Difícil'

    name = models.CharField('nome', max_length=120)
    description = models.TextField('descrição', blank=True)
    difficulty = models.CharField(
        'dificuldade', max_length=10, choices=Difficulty.choices
    )
    city = models.CharField('cidade', max_length=100)
    state = models.CharField('estado (UF)', max_length=2)
    meeting_point = models.CharField('ponto de encontro', max_length=200, blank=True)
    latitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
    )
    longitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True,
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
    )
    distance_km = models.DecimalField(
        'distância (km)', max_digits=6, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0)],
    )
    starts_at = models.DateTimeField('data/hora de início')
    max_participants = models.PositiveIntegerField(
        'vagas', validators=[MinValueValidator(1)]
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='created_trails',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['starts_at']

    def __str__(self):
        return f'{self.name} ({self.city}/{self.state})'


class Enrollment(models.Model):
    """Inscrição de um usuário em uma trilha.

    Cancelar não apaga o registro: muda o status para 'cancelada', o que
    preserva o histórico e permite se inscrever de novo depois.
    """

    class Status(models.TextChoices):
        ACTIVE = 'ativa', 'Ativa'
        CANCELLED = 'cancelada', 'Cancelada'

    trail = models.ForeignKey(Trail, on_delete=models.CASCADE, related_name='enrollments')
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='enrollments'
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    enrolled_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['trail', 'user'], name='unique_enrollment_per_trail'),
        ]

    def __str__(self):
        return f'{self.user} -> {self.trail} ({self.status})'


class TrackRecord(models.Model):
    """Trajeto (GPS) percorrido por um participante em uma trilha.

    Fase 1: os pontos são enviados de uma vez, ao final da atividade, como uma
    lista de {lat, lng, timestamp}. A distância é calculada no servidor.
    """

    trail = models.ForeignKey(Trail, on_delete=models.CASCADE, related_name='tracks')
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='tracks'
    )
    points = models.JSONField(default=list)
    distance_km = models.DecimalField(max_digits=7, decimal_places=3, default=0)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Trajeto de {self.user} em {self.trail}'
