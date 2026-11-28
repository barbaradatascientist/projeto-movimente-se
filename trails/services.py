"""Regras de negócio do módulo de trilhas.

As views só recebem a requisição e devolvem a resposta; tudo o que é regra
(vagas, datas, quem pode o quê) fica aqui, para ser fácil de testar e reaproveitar.
"""
from .models import Enrollment


class BusinessRuleError(Exception):
    """Erro de regra de negócio. A view transforma em resposta HTTP."""

    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def active_enrollments_count(trail):
    return trail.enrollments.filter(status=Enrollment.Status.ACTIVE).count()


def is_enrolled(trail, user):
    if not user or not user.is_authenticated:
        return False
    return trail.enrollments.filter(user=user, status=Enrollment.Status.ACTIVE).exists()
