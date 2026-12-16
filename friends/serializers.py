from rest_framework import serializers

from users.services import user_brief

from . import services
from .models import FriendRequest


class FriendRequestSerializer(serializers.ModelSerializer):
    from_user = serializers.SerializerMethodField()
    to_user = serializers.SerializerMethodField()

    class Meta:
        model = FriendRequest
        fields = ['id', 'from_user', 'to_user', 'status', 'created_at']

    def get_from_user(self, obj):
        return user_brief(obj.from_user)

    def get_to_user(self, obj):
        return user_brief(obj.to_user)


def user_with_relation(viewer, user):
    """Usuário (id, nome, foto) + relação com quem está vendo. Nunca inclui e-mail."""
    rel, request_id = services.relation(viewer, user)
    return {**user_brief(user), 'relation': rel, 'request_id': request_id}
