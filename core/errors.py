from rest_framework import status
from rest_framework.exceptions import APIException


class Conflict(APIException):
    """409: a ação conflita com o estado atual (duplicidade, já respondido...)."""
    status_code = status.HTTP_409_CONFLICT
    default_detail = 'Conflito com o estado atual do recurso.'
    default_code = 'conflict'
