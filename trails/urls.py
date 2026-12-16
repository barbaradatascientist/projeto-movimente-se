from django.urls import path

from . import views

app_name = 'trails'

urlpatterns = [
    path('trails', views.TrailListCreateView.as_view(), name='list-create'),
    path('trails/<int:pk>', views.TrailDetailView.as_view(), name='detail'),
    path('trails/<int:pk>/enroll', views.TrailEnrollView.as_view(), name='enroll'),
    path('activity-types', views.ActivityTypeListView.as_view(), name='activity-types'),
    path('trails/filter-options', views.FilterOptionsView.as_view(), name='filter-options'),
    path('trails/<int:pk>/complete', views.TrailCompleteView.as_view(), name='complete'),
    path('trails/<int:pk>/cancel', views.TrailCancelView.as_view(), name='cancel'),
    path('trails/<int:pk>/invitable-friends', views.InvitableFriendsView.as_view(), name='invitable-friends'),
    path('trails/<int:pk>/invitations', views.InvitationCreateView.as_view(), name='invitations'),
    path('me/trails', views.MyTrailsView.as_view(), name='my-trails'),
    path('me/enrollments', views.MyEnrollmentsView.as_view(), name='my-enrollments'),
    path('trails/<int:pk>/tracks', views.TrailTrackListCreateView.as_view(), name='tracks'),
]
