from django.urls import path

from . import views

app_name = 'friends'
urlpatterns = [
    path('users/search', views.UserSearchView.as_view(), name='user-search'),
    path('users/<int:pk>', views.UserProfileView.as_view(), name='user-profile'),
    path('friends', views.FriendListView.as_view(), name='list'),
    path('friends/requests', views.RequestListCreateView.as_view(), name='requests'),
    path('friends/requests/<int:pk>/<str:action>', views.RequestActionView.as_view(), name='request-action'),
    path('friends/<int:user_id>', views.FriendDetailView.as_view(), name='detail'),
]
