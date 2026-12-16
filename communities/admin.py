from django.contrib import admin

from .models import Challenge, Comment, Community, Membership, Post


@admin.register(Community)
class CommunityAdmin(admin.ModelAdmin):
    list_display = ['name', 'created_by', 'created_at']
    search_fields = ['name']


admin.site.register([Membership, Post, Comment, Challenge])
