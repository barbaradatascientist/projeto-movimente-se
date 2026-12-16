from django.urls import path

from . import views

app_name = 'communities'
urlpatterns = [
    path('communities', views.CommunityListCreateView.as_view(), name='list-create'),
    path('communities/<int:pk>', views.CommunityDetailView.as_view(), name='detail'),
    path('communities/<int:pk>/join', views.JoinCommunityView.as_view(), name='join'),
    path('communities/<int:pk>/membership', views.LeaveCommunityView.as_view(), name='leave'),
    path('communities/<int:pk>/members', views.MemberListView.as_view(), name='members'),
    path('communities/<int:pk>/members/<int:user_id>', views.MemberDetailView.as_view(), name='member'),
    path('communities/<int:pk>/posts', views.PostListCreateView.as_view(), name='posts'),
    path('communities/<int:pk>/challenges', views.ChallengeListCreateView.as_view(), name='challenges'),
    path('posts/<int:pk>', views.PostDeleteView.as_view(), name='post-delete'),
    path('posts/<int:pk>/like', views.PostLikeView.as_view(), name='post-like'),
    path('posts/<int:pk>/comments', views.CommentListCreateView.as_view(), name='comments'),
    path('comments/<int:pk>', views.CommentDeleteView.as_view(), name='comment-delete'),
    path('challenges/<int:pk>', views.ChallengeDetailView.as_view(), name='challenge'),
    path('challenges/<int:pk>/join', views.ChallengeJoinView.as_view(), name='challenge-join'),
    path('challenges/<int:pk>/posts', views.ChallengePostListView.as_view(), name='challenge-posts'),
    path('communities/<int:pk>/challenge-suggestions', views.SuggestionListCreateView.as_view(), name='suggestions'),
    path('challenge-suggestions/<int:pk>/<str:action>', views.SuggestionReviewView.as_view(), name='suggestion-review'),
    path('communities/<int:pk>/taggable-friends', views.TaggableFriendsView.as_view(), name='taggable-friends'),
]
