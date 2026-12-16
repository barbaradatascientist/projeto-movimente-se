from .models import Profile


def display_name(user):
    """Nome mostrado a outras pessoas. Nunca expõe o e-mail (que é o username)."""
    return user.first_name or 'Participante'


def avatar_url(user):
    """URL da foto de perfil ou None. Funciona mesmo para usuários sem Profile."""
    try:
        avatar = user.profile.avatar
    except Profile.DoesNotExist:
        return None
    return avatar.url if avatar else None


def user_brief(user):
    """Representação pública mínima de um usuário (id, nome, foto)."""
    return {'id': user.id, 'name': display_name(user), 'avatar_url': avatar_url(user)}


def _profile_of(user):
    """Usa o Profile já ligado ao objeto `user` (mantém o cache coerente na mesma requisição)."""
    try:
        return user.profile
    except Profile.DoesNotExist:
        return Profile(user=user)


def set_avatar(user, file):
    """Salva a nova foto removendo a anterior do disco."""
    profile = _profile_of(user)
    if profile.avatar:
        profile.avatar.delete(save=False)
    profile.avatar = file
    profile.save()
    return profile


def remove_avatar(user):
    profile = _profile_of(user)
    if profile.pk and profile.avatar:
        profile.avatar.delete(save=False)
        profile.avatar = None
        profile.save()
