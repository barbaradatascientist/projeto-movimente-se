from django.contrib import admin

from .models import ActivityType, Enrollment, TrackRecord, Trail


class EnrollmentInline(admin.TabularInline):
    model = Enrollment
    extra = 0
    readonly_fields = ['enrolled_at', 'cancelled_at']


@admin.register(Trail)
class TrailAdmin(admin.ModelAdmin):
    list_display = ['name', 'difficulty', 'city', 'state', 'starts_at', 'max_participants']
    list_filter = ['difficulty', 'state']
    search_fields = ['name', 'city']
    inlines = [EnrollmentInline]


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ['trail', 'user', 'status', 'enrolled_at']
    list_filter = ['status']


@admin.register(TrackRecord)
class TrackRecordAdmin(admin.ModelAdmin):
    list_display = ['trail', 'user', 'distance_km', 'created_at']


@admin.register(ActivityType)
class ActivityTypeAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'order', 'is_other', 'active']
    list_editable = ['order', 'active']
    prepopulated_fields = {'slug': ('name',)}
