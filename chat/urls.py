from django.urls import path

from . import views

app_name = 'chat'
urlpatterns = [
    path('chat/conversations', views.ConversationListCreateView.as_view(), name='conversations'),
    path('chat/conversations/<int:pk>/messages', views.MessageListCreateView.as_view(), name='messages'),
    path('chat/activities', views.ActivityChatListView.as_view(), name='activity-chats'),
    path('chat/activities/<int:trail_id>', views.ActivityChatInfoView.as_view(), name='activity-chat'),
    path('chat/activities/<int:trail_id>/messages', views.ActivityMessageListCreateView.as_view(),
         name='activity-messages'),
]
