from django.utils import timezone
from rest_framework import serializers

from communities.models import Community, Membership
from users.services import avatar_url, display_name

from . import services
from .models import ActivityType, Enrollment, TrackRecord, Trail


class TrailSerializer(serializers.ModelSerializer):
    """Usado para criar e listar trilhas."""

    created_by = serializers.SerializerMethodField()
    community = serializers.PrimaryKeyRelatedField(
        queryset=Community.objects.all(), required=False, allow_null=True
    )
    activity_type = serializers.SlugRelatedField(
        slug_field='slug', queryset=ActivityType.objects.filter(active=True))
    activity_type_name = serializers.CharField(source='activity_type.name', read_only=True)
    activity_label = serializers.SerializerMethodField()
    community_name = serializers.SerializerMethodField()
    organizer_in_community = serializers.SerializerMethodField()
    organizer_communities = serializers.SerializerMethodField()
    enrolled_count = serializers.SerializerMethodField()
    spots_left = serializers.SerializerMethodField()

    class Meta:
        model = Trail
        fields = [
            'id', 'name', 'description', 'activity_type', 'activity_type_name', 'custom_type_name',
            'activity_label', 'status', 'visibility', 'community', 'community_name',
            'organizer_in_community', 'organizer_communities', 'difficulty', 'city', 'state',
            'meeting_point', 'latitude', 'longitude', 'distance_km',
            'starts_at', 'max_participants', 'enrolled_count', 'spots_left',
            'created_by', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'status', 'created_at', 'updated_at']

    def get_activity_label(self, obj):
        # "Outros" mostra o nome informado pelo organizador; as demais, o nome da categoria.
        if obj.activity_type.is_other and obj.custom_type_name:
            return obj.custom_type_name
        return obj.activity_type.name

    def get_created_by(self, obj):
        return {'id': obj.created_by_id, 'name': display_name(obj.created_by),
                'avatar_url': avatar_url(obj.created_by)}

    def get_community_name(self, obj):
        return obj.community.name if obj.community_id else None

    def _organizer_memberships(self, obj):
        # A view pré-carrega (prefetch) estas relações na listagem.
        return list(obj.created_by.community_memberships.all())

    def get_organizer_in_community(self, obj):
        return bool(self._organizer_memberships(obj))

    def get_organizer_communities(self, obj):
        return [m.community.name for m in self._organizer_memberships(obj)[:3]]

    def get_enrolled_count(self, obj):
        # Na listagem o valor já vem anotado pela queryset (evita N+1).
        count = getattr(obj, 'active_count', None)
        return count if count is not None else services.active_enrollments_count(obj)

    def get_spots_left(self, obj):
        return max(obj.max_participants - self.get_enrolled_count(obj), 0)

    def validate_state(self, value):
        value = value.strip().upper()
        if len(value) != 2 or not value.isalpha():
            raise serializers.ValidationError('Use a sigla do estado com 2 letras (ex: MG).')
        return value

    def validate_max_participants(self, value):
        if self.instance is not None:
            enrolled = services.active_enrollments_count(self.instance)
            if value < enrolled:
                raise serializers.ValidationError(
                    f'Já há {enrolled} inscritos; as vagas não podem ser menores que isso.'
                )
        return value

    def validate_starts_at(self, value):
        if value <= timezone.now():
            raise serializers.ValidationError('A data de início precisa ser no futuro.')
        return value

    def _validate_type(self, attrs):
        inst = self.instance
        atype = attrs.get('activity_type', inst.activity_type if inst else None)
        custom = attrs.get('custom_type_name', inst.custom_type_name if inst else '').strip()
        if atype is not None and atype.is_other:
            if not custom:
                raise serializers.ValidationError(
                    {'custom_type_name': 'Informe o nome da atividade ao escolher "Outros".'})
            attrs['custom_type_name'] = custom
        else:
            attrs['custom_type_name'] = ''

    def validate(self, attrs):
        if self.instance is not None and self.instance.status != Trail.Status.ACTIVE:
            raise serializers.ValidationError('Atividades encerradas ou canceladas não podem ser editadas.')
        self._validate_type(attrs)
        self._validate_visibility(attrs)
        has_lat = attrs.get('latitude') is not None
        has_lng = attrs.get('longitude') is not None
        if has_lat != has_lng:
            raise serializers.ValidationError(
                'Informe latitude e longitude juntas, ou nenhuma das duas.'
            )
        return attrs


    def _validate_visibility(self, attrs):
        inst = self.instance
        visibility = attrs.get('visibility', inst.visibility if inst else Trail.Visibility.PUBLIC)
        if 'community' in attrs:
            community = attrs['community']
        else:
            community = inst.community if inst else None
        if visibility == Trail.Visibility.PUBLIC:
            attrs['community'] = None  # atividade pública não pertence a uma comunidade
            return
        if community is None:
            raise serializers.ValidationError(
                {'community': 'Escolha a comunidade para uma atividade exclusiva.'})
        user = self.context['request'].user
        if not Membership.objects.filter(community=community, user=user).exists():
            raise serializers.ValidationError(
                {'community': 'Você precisa ser membro da comunidade escolhida.'})
        attrs['community'] = community


class ParticipantSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source='user.id')
    name = serializers.SerializerMethodField()

    class Meta:
        model = Enrollment
        fields = ['id', 'name', 'avatar_url', 'enrolled_at']

    def get_name(self, obj):
        return display_name(obj.user)

    avatar_url = serializers.SerializerMethodField()

    def get_avatar_url(self, obj):
        return avatar_url(obj.user)


class TrailDetailSerializer(TrailSerializer):
    """Detalhe: inclui participantes e se o usuário logado está inscrito."""

    participants = serializers.SerializerMethodField()
    is_guide = serializers.SerializerMethodField()
    can_chat = serializers.SerializerMethodField()
    chat_closed_reason = serializers.SerializerMethodField()
    is_enrolled = serializers.SerializerMethodField()

    class Meta(TrailSerializer.Meta):
        fields = TrailSerializer.Meta.fields + ['participants', 'is_guide', 'can_chat', 'chat_closed_reason',
                                                  'is_enrolled']

    def get_is_guide(self, obj):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        return bool(user and user.is_authenticated and obj.created_by_id == user.id)

    def get_can_chat(self, obj):
        user = getattr(self.context.get('request'), 'user', None)
        return bool(user and user.is_authenticated and services.can_access_chat(user, obj))

    def get_chat_closed_reason(self, obj):
        return services.chat_closed_reason(obj)

    def get_participants(self, obj):
        # Só o guia da trilha vê quem está inscrito (privacidade dos participantes).
        if not self.get_is_guide(obj):
            return []
        active = obj.enrollments.filter(
            status=Enrollment.Status.ACTIVE
        ).select_related('user').order_by('enrolled_at')
        return ParticipantSerializer(active, many=True).data

    def get_is_enrolled(self, obj):
        request = self.context.get('request')
        return services.is_enrolled(obj, getattr(request, 'user', None))


class EnrollmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Enrollment
        fields = ['id', 'trail', 'user', 'status', 'enrolled_at', 'cancelled_at']
        read_only_fields = fields


class MyEnrollmentSerializer(serializers.ModelSerializer):
    """Inscrição do usuário logado, já com a trilha aninhada (tela 'Inscritos')."""
    trail = TrailSerializer()

    class Meta:
        model = Enrollment
        fields = ['id', 'trail', 'status', 'enrolled_at', 'cancelled_at']
        read_only_fields = fields


class TrackPointSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lng = serializers.FloatField(min_value=-180, max_value=180)
    timestamp = serializers.DateTimeField(required=False)


class TrackRecordSerializer(serializers.ModelSerializer):
    points = TrackPointSerializer(many=True)
    user = serializers.SerializerMethodField()

    class Meta:
        model = TrackRecord
        fields = [
            'id', 'trail', 'user', 'points', 'distance_km',
            'started_at', 'finished_at', 'created_at',
        ]
        read_only_fields = [
            'id', 'trail', 'user', 'distance_km', 'started_at', 'finished_at', 'created_at',
        ]

    MAX_POINTS = 10_000

    def get_user(self, obj):
        return {'id': obj.user_id, 'name': display_name(obj.user), 'avatar_url': avatar_url(obj.user)}

    def validate_points(self, value):
        if len(value) < 2:
            raise serializers.ValidationError('Envie pelo menos 2 pontos.')
        if len(value) > self.MAX_POINTS:
            raise serializers.ValidationError(f'Máximo de {self.MAX_POINTS} pontos por trajeto.')
        return value
