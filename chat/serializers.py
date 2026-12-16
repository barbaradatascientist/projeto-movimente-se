from rest_framework import serializers

from users.services import user_brief

from .models import ActivityMessage, Message


class MessageSerializer(serializers.ModelSerializer):
    sender = serializers.SerializerMethodField()
    mine = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = ['id', 'sender', 'mine', 'text', 'created_at']
        read_only_fields = ['id', 'created_at']

    def get_sender(self, obj):
        return user_brief(obj.sender)

    def get_mine(self, obj):
        return obj.sender_id == self.context['request'].user.id

    def validate_text(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('A mensagem não pode ser vazia.')
        return value


class ActivityMessageSerializer(MessageSerializer):
    class Meta(MessageSerializer.Meta):
        model = ActivityMessage


class ConversationSerializer(serializers.Serializer):
    """Item da lista de conversas: o outro participante e a última mensagem."""

    def to_representation(self, conv):
        me = self.context['request'].user
        last = conv.messages.order_by('-id').first()
        return {
            'id': conv.id,
            'other_user': user_brief(conv.other_user(me)),
            'last_message': None if last is None else {
                'text': last.text, 'created_at': last.created_at, 'mine': last.sender_id == me.id,
            },
        }
