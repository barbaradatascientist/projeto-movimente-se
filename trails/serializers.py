from django.utils import timezone
from rest_framework import serializers

from . import services
from .models import Enrollment, TrackRecord, Trail


class TrailSerializer(serializers.ModelSerializer):
    """Usado para criar e listar trilhas."""

    created_by = serializers.SerializerMethodField()
    enrolled_count = serializers.SerializerMethodField()
    spots_left = serializers.SerializerMethodField()

    class Meta:
        model = Trail
        fields = [
            'id', 'name', 'description', 'difficulty', 'city', 'state',
            'meeting_point', 'latitude', 'longitude', 'distance_km',
            'starts_at', 'max_participants', 'enrolled_count', 'spots_left',
            'created_by', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    def get_created_by(self, obj):
        return {'id': obj.created_by_id, 'username': obj.created_by.username}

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

    def validate_starts_at(self, value):
        if value <= timezone.now():
            raise serializers.ValidationError('A data de início precisa ser no futuro.')
        return value

    def validate(self, attrs):
        has_lat = attrs.get('latitude') is not None
        has_lng = attrs.get('longitude') is not None
        if has_lat != has_lng:
            raise serializers.ValidationError(
                'Informe latitude e longitude juntas, ou nenhuma das duas.'
            )
        return attrs


class ParticipantSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source='user.id')
    username = serializers.CharField(source='user.username')

    class Meta:
        model = Enrollment
        fields = ['id', 'username', 'enrolled_at']


class TrailDetailSerializer(TrailSerializer):
    """Detalhe: inclui participantes e se o usuário logado está inscrito."""

    participants = serializers.SerializerMethodField()
    is_enrolled = serializers.SerializerMethodField()

    class Meta(TrailSerializer.Meta):
        fields = TrailSerializer.Meta.fields + ['participants', 'is_enrolled']

    def get_participants(self, obj):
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
        return {'id': obj.user_id, 'username': obj.user.username}

    def validate_points(self, value):
        if len(value) < 2:
            raise serializers.ValidationError('Envie pelo menos 2 pontos.')
        if len(value) > self.MAX_POINTS:
            raise serializers.ValidationError(f'Máximo de {self.MAX_POINTS} pontos por trajeto.')
        return value
