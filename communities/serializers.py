from django.utils import timezone
from rest_framework import serializers

from core.images import validate_photo
from users.services import user_brief

from . import progress
from .models import (
    Challenge, ChallengeEntry, ChallengeParticipation, ChallengeSuggestion, Comment, Community,
    Membership, Post,
)


class CommunitySerializer(serializers.ModelSerializer):
    """Leitura/criação/edição. member_count e my_role vêm anotados pela queryset."""
    cover = serializers.ImageField(write_only=True, required=False, allow_null=True,
                                   validators=[validate_photo])
    cover_url = serializers.SerializerMethodField()
    member_count = serializers.IntegerField(read_only=True, default=1)
    my_role = serializers.CharField(read_only=True, default=None)
    leader = serializers.SerializerMethodField()

    class Meta:
        model = Community
        fields = ['id', 'name', 'description', 'cover', 'cover_url', 'member_count',
                  'my_role', 'leader', 'created_at']
        read_only_fields = ['id', 'created_at']

    def get_cover_url(self, obj):
        return obj.cover.url if obj.cover else None

    def get_leader(self, obj):
        return user_brief(obj.created_by)

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('Informe o nome da comunidade.')
        clash = Community.objects.filter(name__iexact=value)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError('Já existe uma comunidade com este nome.')
        return value


class MemberSerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField()

    class Meta:
        model = Membership
        fields = ['user', 'role', 'joined_at']

    def get_user(self, obj):
        return user_brief(obj.user)


class RoleChangeSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=[Membership.Role.MODERATOR, Membership.Role.MEMBER])


# ---------------------------------------------------------------------------
# Feed
# ---------------------------------------------------------------------------
class PostSerializer(serializers.ModelSerializer):
    """Leitura de publicação. like_count, comment_count, liked_by_me e author_role vêm anotados."""
    author = serializers.SerializerMethodField()
    image_url = serializers.SerializerMethodField()
    like_count = serializers.IntegerField(read_only=True)
    comment_count = serializers.IntegerField(read_only=True)
    liked_by_me = serializers.BooleanField(read_only=True)
    author_role = serializers.CharField(read_only=True, default=None)
    can_delete = serializers.SerializerMethodField()
    tagged = serializers.SerializerMethodField()
    challenge = serializers.SerializerMethodField()

    class Meta:
        model = Post
        fields = ['id', 'community', 'author', 'author_role', 'text', 'image_url', 'created_at',
                  'tagged', 'challenge', 'like_count', 'comment_count', 'liked_by_me', 'can_delete']

    def get_author(self, obj):
        return user_brief(obj.author)

    def get_image_url(self, obj):
        return obj.image.url if obj.image else None

    def get_tagged(self, obj):
        return [user_brief(u) for u in obj.tagged.all()]

    def get_challenge(self, obj):
        """Desafio ligado à publicação (relação real) + valor registrado; a hashtag é só visual."""
        if obj.challenge_id is None:
            return None
        entry = getattr(obj, 'challenge_entry', None)
        return {
            'id': obj.challenge_id, 'name': obj.challenge.name, 'hashtag': progress.hashtag(obj.challenge),
            'unit': progress.unit_for(obj.challenge),
            'value': entry.value if entry else None,
        }

    def get_can_delete(self, obj):
        # Autor ou líder da comunidade (my_role é calculado na view e passado no contexto).
        user = self.context['request'].user
        return obj.author_id == user.id or self.context.get('my_role') == Membership.Role.LEADER


class PostCreateSerializer(serializers.Serializer):
    text = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    image = serializers.ImageField(required=False, validators=[validate_photo])
    tagged = serializers.ListField(child=serializers.IntegerField(), required=False, max_length=10)
    challenge = serializers.IntegerField(required=False)
    challenge_value = serializers.CharField(required=False, allow_blank=True, max_length=20)

    def validate(self, attrs):
        attrs['text'] = attrs.get('text', '').strip()
        if not attrs['text'] and not attrs.get('image') and not attrs.get('challenge'):
            raise serializers.ValidationError('Escreva um texto ou envie uma foto.')
        if attrs.get('challenge') and not str(attrs.get('challenge_value', '')).strip():
            raise serializers.ValidationError({'challenge_value': 'Informe o valor realizado no desafio.'})
        attrs['tagged'] = list(dict.fromkeys(attrs.get('tagged', [])))   # sem repetidos
        return attrs


class CommentSerializer(serializers.ModelSerializer):
    author = serializers.SerializerMethodField()
    can_delete = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = ['id', 'post', 'author', 'text', 'created_at', 'can_delete']
        read_only_fields = ['id', 'post', 'created_at']

    def get_author(self, obj):
        return user_brief(obj.author)

    def get_can_delete(self, obj):
        user = self.context['request'].user
        return obj.author_id == user.id or self.context.get('my_role') == Membership.Role.LEADER

    def validate_text(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('O comentário não pode ser vazio.')
        return value


# ---------------------------------------------------------------------------
# Desafios e sugestões
# ---------------------------------------------------------------------------
class ChallengeFieldsMixin:
    """Validações comuns a desafios e sugestões de desafio."""

    def validate(self, attrs):
        starts = attrs.get('starts_on', getattr(self.instance, 'starts_on', None))
        ends = attrs.get('ends_on', getattr(self.instance, 'ends_on', None))
        if starts and ends and ends < starts:
            raise serializers.ValidationError(
                {'ends_on': 'A data de encerramento não pode ser anterior ao início.'})
        if 'ends_on' in attrs and ends < timezone.localdate():
            raise serializers.ValidationError({'ends_on': 'A data de encerramento já passou.'})
        if self.instance and attrs.get('metric', self.instance.metric) != self.instance.metric:
            raise serializers.ValidationError({'metric': 'O tipo de meta não pode mudar depois de criado.'})
        return attrs

    def validate_goal(self, value):
        if value <= 0:
            raise serializers.ValidationError('A meta deve ser maior que zero.')
        return value

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('Informe o nome do desafio.')
        return value


class ChallengeSerializer(ChallengeFieldsMixin, serializers.ModelSerializer):
    unit = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()
    hashtag = serializers.SerializerMethodField()
    created_by = serializers.SerializerMethodField()
    approved_by = serializers.SerializerMethodField()
    participant_count = serializers.IntegerField(read_only=True, default=0)
    is_participant = serializers.SerializerMethodField()
    my_progress = serializers.SerializerMethodField()
    my_percent = serializers.SerializerMethodField()

    class Meta:
        model = Challenge
        fields = ['id', 'community', 'name', 'description', 'metric', 'unit', 'goal', 'starts_on',
                  'ends_on', 'status', 'hashtag', 'created_by', 'approved_by', 'created_at',
                  'participant_count', 'is_participant', 'my_progress', 'my_percent']
        read_only_fields = ['id', 'community', 'created_at']

    def get_unit(self, obj):
        return progress.unit_for(obj)

    def get_status(self, obj):
        return progress.status_for(obj)

    def get_hashtag(self, obj):
        return progress.hashtag(obj)

    def get_created_by(self, obj):
        return user_brief(obj.created_by)

    def get_approved_by(self, obj):
        return user_brief(obj.approved_by) if obj.approved_by_id else None

    def _joined_ids(self):
        # Um conjunto por requisição: evita uma consulta por desafio.
        if not hasattr(self, '_joined'):
            user = self.context['request'].user
            self._joined = set(
                ChallengeParticipation.objects.filter(user=user).values_list('challenge_id', flat=True)
            )
        return self._joined

    def get_is_participant(self, obj):
        return obj.id in self._joined_ids()

    def get_my_progress(self, obj):
        if obj.id not in self._joined_ids():
            return None
        return progress.progress_for(self.context['request'].user, obj)

    def get_my_percent(self, obj):
        value = self.get_my_progress(obj)
        return None if value is None else progress.percent(value, obj.goal)


class ChallengeDetailSerializer(ChallengeSerializer):
    """Detalhe: andamento individual de cada participante e total coletivo."""
    participants = serializers.SerializerMethodField()
    collective_progress = serializers.SerializerMethodField()
    my_entries = serializers.SerializerMethodField()

    class Meta(ChallengeSerializer.Meta):
        fields = ChallengeSerializer.Meta.fields + ['participants', 'collective_progress', 'my_entries']

    def _board(self, obj):
        if not hasattr(self, '_board_cache'):
            rows = []
            for part in obj.participations.select_related('user__profile'):
                value = progress.progress_for(part.user, obj)
                rows.append({'user': user_brief(part.user), 'progress': value,
                             'percent': progress.percent(value, obj.goal)})
            rows.sort(key=lambda r: r['progress'], reverse=True)
            self._board_cache = rows
        return self._board_cache

    def get_participants(self, obj):
        return self._board(obj)

    def get_collective_progress(self, obj):
        return sum((r['progress'] for r in self._board(obj)), 0)

    def get_my_entries(self, obj):
        user = self.context['request'].user
        return ChallengeEntrySerializer(obj.entries.filter(user=user)[:50], many=True).data


class ChallengeEntrySerializer(serializers.ModelSerializer):
    """Somente leitura: os registros nascem junto com publicações (ver PostListCreateView)."""

    class Meta:
        model = ChallengeEntry
        fields = ['id', 'value', 'note', 'date', 'post', 'created_at']
        read_only_fields = fields


class SuggestionSerializer(ChallengeFieldsMixin, serializers.ModelSerializer):
    unit = serializers.SerializerMethodField()
    suggested_by = serializers.SerializerMethodField()
    reviewed_by = serializers.SerializerMethodField()

    class Meta:
        model = ChallengeSuggestion
        fields = ['id', 'community', 'name', 'description', 'metric', 'unit', 'goal', 'starts_on', 'ends_on',
                  'status', 'reject_reason', 'suggested_by', 'reviewed_by', 'reviewed_at', 'challenge',
                  'created_at']
        read_only_fields = ['id', 'community', 'status', 'reject_reason', 'reviewed_at', 'challenge',
                            'created_at']

    def get_unit(self, obj):
        return progress.METRICS[obj.metric]['unit']

    def get_suggested_by(self, obj):
        return user_brief(obj.suggested_by)

    def get_reviewed_by(self, obj):
        return user_brief(obj.reviewed_by) if obj.reviewed_by_id else None
