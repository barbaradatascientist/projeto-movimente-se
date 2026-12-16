from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .models import Notification
from .serializers import NotificationSerializer

IsAuth = [permissions.IsAuthenticated]


class NotificationListView(generics.ListAPIView):
    """GET /notifications?unread=true -> avisos do usuário logado (mais recentes primeiro)."""
    serializer_class = NotificationSerializer
    permission_classes = IsAuth

    def get_queryset(self):
        qs = Notification.objects.filter(user=self.request.user).select_related('actor__profile')
        if self.request.query_params.get('unread', '').lower() in ('1', 'true'):
            qs = qs.filter(read_at__isnull=True)
        return qs


class UnreadCountView(APIView):
    """GET /notifications/unread-count"""
    permission_classes = IsAuth

    def get(self, request):
        return Response({'count': services.unread_count(request.user)})


class MarkReadView(APIView):
    """POST /notifications/:id/read (só o dono)"""
    permission_classes = IsAuth

    def post(self, request, pk):
        notification = get_object_or_404(Notification, pk=pk, user=request.user)
        services.mark_read(request.user, notification_id=notification.pk)
        return Response({'count': services.unread_count(request.user)})


class MarkAllReadView(APIView):
    """POST /notifications/read-all"""
    permission_classes = IsAuth

    def post(self, request):
        services.mark_read(request.user)
        return Response({'count': 0})
