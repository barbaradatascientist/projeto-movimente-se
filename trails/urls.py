from django.urls import path

from . import views

app_name = 'trails'

urlpatterns = [
    path('trails', views.TrailListCreateView.as_view(), name='list-create'),
    path('trails/<int:pk>', views.TrailDetailView.as_view(), name='detail'),
    path('trails/<int:pk>/enroll', views.TrailEnrollView.as_view(), name='enroll'),
    path('trails/<int:pk>/tracks', views.TrailTrackListCreateView.as_view(), name='tracks'),
]
