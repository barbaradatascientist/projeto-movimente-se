from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from core.images import community_cover_path, post_photo_path

User = settings.AUTH_USER_MODEL


class Community(models.Model):
    """Grupo de pessoas que se organizam para praticar atividades juntas."""
    name = models.CharField('nome', max_length=80)
    description = models.TextField('descrição', blank=True, max_length=1000)
    cover = models.ImageField('capa', upload_to=community_cover_path, null=True, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='created_communities')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        constraints = [
            # Não permite duas comunidades com o mesmo nome (ignorando maiúsculas/minúsculas).
            models.UniqueConstraint(Lower('name'), name='unique_community_name_ci'),
        ]

    def __str__(self):
        return self.name


class Membership(models.Model):
    """Participação de um usuário em uma comunidade, com o seu papel."""

    class Role(models.TextChoices):
        LEADER = 'leader', 'Líder'
        MODERATOR = 'moderator', 'Moderador'
        MEMBER = 'member', 'Membro'

    community = models.ForeignKey(Community, on_delete=models.CASCADE, related_name='memberships')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='community_memberships')
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.MEMBER)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['joined_at', 'id']
        constraints = [
            models.UniqueConstraint(fields=['community', 'user'], name='unique_membership'),
            # Cada comunidade tem exatamente um líder.
            models.UniqueConstraint(
                fields=['community'], condition=Q(role='leader'), name='one_leader_per_community'
            ),
        ]

    def __str__(self):
        return f'{self.user} em {self.community} ({self.role})'


class Post(models.Model):
    """Publicação no feed da comunidade: texto e/ou foto."""
    community = models.ForeignKey(Community, on_delete=models.CASCADE, related_name='posts')
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='community_posts')
    text = models.TextField(blank=True, max_length=2000)
    image = models.ImageField(upload_to=post_photo_path, null=True, blank=True)
    # Pessoas marcadas (precisam ser amigas do autor e membros da comunidade).
    tagged = models.ManyToManyField(User, blank=True, related_name='tagged_in_posts')
    # Relação REAL com o desafio (a hashtag mostrada na tela é só identificação visual).
    # Se o desafio for excluído a publicação continua no feed.
    challenge = models.ForeignKey('Challenge', null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name='posts')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']


class PostLike(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='likes')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='post_likes')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['post', 'user'], name='unique_like_per_user')]


class Comment(models.Model):
    """Comentário de uma publicação. Somente texto (sem campo de arquivo, de propósito)."""
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='comments')
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='post_comments')
    text = models.CharField(max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']


class Challenge(models.Model):
    """Desafio coletivo da comunidade (ex.: 30 km em trilhas em janeiro)."""

    class Metric(models.TextChoices):
        DISTANCE = 'distance_km', 'Quilômetros'
        ACTIVITIES = 'activity_count', 'Atividades'
        HOURS = 'hours', 'Horas'

    community = models.ForeignKey(Community, on_delete=models.CASCADE, related_name='challenges')
    name = models.CharField('nome', max_length=120)
    description = models.TextField('descrição', blank=True, max_length=1000)
    metric = models.CharField('tipo de meta', max_length=20, choices=Metric.choices)
    goal = models.DecimalField(
        'meta', max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))]
    )
    starts_on = models.DateField('início')
    ends_on = models.DateField('encerramento')
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='created_challenges')
    # Preenchido quando o desafio nasceu de uma sugestão de membro: quem aprovou (o líder).
    approved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-starts_on', '-id']
        constraints = [
            models.CheckConstraint(condition=Q(ends_on__gte=models.F('starts_on')), name='challenge_dates_ok'),
            models.CheckConstraint(condition=Q(goal__gt=0), name='challenge_goal_positive'),
        ]

    def __str__(self):
        return f'{self.name} ({self.community})'


class ChallengeParticipation(models.Model):
    challenge = models.ForeignKey(Challenge, on_delete=models.CASCADE, related_name='participations')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='challenge_participations')
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['joined_at', 'id']
        constraints = [
            models.UniqueConstraint(fields=['challenge', 'user'], name='unique_challenge_participation')
        ]


class ChallengeEntry(models.Model):
    """Participação registrada no desafio (valor realizado).

    Hoje nasce junto com uma publicação do feed (`post`): apagar a publicação desfaz o registro.
    Registros antigos (feitos pelo formulário manual, `post` vazio) continuam sendo contados.
    """
    challenge = models.ForeignKey(Challenge, on_delete=models.CASCADE, related_name='entries')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='challenge_entries')
    post = models.OneToOneField(Post, null=True, blank=True, on_delete=models.CASCADE,
                                related_name='challenge_entry')
    value = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])
    note = models.CharField(max_length=200, blank=True)
    date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-id']


class ChallengeSuggestion(models.Model):
    """Desafio sugerido por um membro. Só vira desafio quando o líder aprova."""

    class Status(models.TextChoices):
        PENDING = 'pendente', 'Pendente'
        APPROVED = 'aprovada', 'Aprovada'
        REJECTED = 'recusada', 'Recusada'

    community = models.ForeignKey(Community, on_delete=models.CASCADE, related_name='challenge_suggestions')
    suggested_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='challenge_suggestions')
    name = models.CharField('nome', max_length=120)
    description = models.TextField('descrição', blank=True, max_length=1000)
    metric = models.CharField('tipo de meta', max_length=20, choices=Challenge.Metric.choices)
    goal = models.DecimalField('meta', max_digits=10, decimal_places=2,
                               validators=[MinValueValidator(Decimal('0.01'))])
    starts_on = models.DateField('início')
    ends_on = models.DateField('encerramento')
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    reject_reason = models.CharField('motivo da recusa', max_length=300, blank=True)
    reviewed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    challenge = models.OneToOneField(Challenge, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name='suggestion')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [
            models.CheckConstraint(condition=Q(ends_on__gte=models.F('starts_on')), name='suggestion_dates_ok'),
            models.CheckConstraint(condition=Q(goal__gt=0), name='suggestion_goal_positive'),
        ]
