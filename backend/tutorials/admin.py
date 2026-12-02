from django.contrib import admin

from .models import SavedTutorial


@admin.register(SavedTutorial)
class SavedTutorialAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'skill_level', 'is_completed', 'updated_at')
    list_filter = ('skill_level', 'is_completed')
