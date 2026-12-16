from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from core.images import validate_avatar

from .services import avatar_url

User = get_user_model()


class RegisterSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('Informe seu nome.')
        return value

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError('Já existe uma conta com este e-mail.')
        return value

    def validate(self, attrs):
        probe = User(username=attrs['email'], email=attrs['email'], first_name=attrs['name'])
        try:
            validate_password(attrs['password'], probe)
        except Exception as exc:  # DjangoValidationError
            raise serializers.ValidationError({'password': list(exc.messages)})
        return attrs

    def create(self, data):
        return User.objects.create_user(
            username=data['email'], email=data['email'],
            password=data['password'], first_name=data['name'],
        )


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False)


class UserSerializer(serializers.ModelSerializer):
    """Usuário logado (inclui e-mail — nunca use para mostrar outras pessoas)."""
    name = serializers.CharField(source='first_name')
    avatar_url = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'name', 'email', 'avatar_url']

    def get_avatar_url(self, obj):
        return avatar_url(obj)


class AvatarSerializer(serializers.Serializer):
    avatar = serializers.ImageField(validators=[validate_avatar])
