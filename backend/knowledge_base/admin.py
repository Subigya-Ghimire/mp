from django.contrib import admin
from .models import ResourceCategory, ArtResource, ResourceChunk

@admin.register(ResourceCategory)
class ResourceCategoryAdmin(admin.ModelAdmin):
    prepopulated_fields = {'slug': ('name',)}
    list_display = ('name', 'slug')

@admin.register(ArtResource)
class ArtResourceAdmin(admin.ModelAdmin):
    list_display = ('title', 'kb_id', 'category', 'difficulty_level', 'source', 'created_at')
    list_filter = ('category', 'difficulty_level', 'source')
    search_fields = ('title', 'content', 'tags', 'kb_id')

@admin.register(ResourceChunk)
class ResourceChunkAdmin(admin.ModelAdmin):
    list_display = ('resource', 'chunk_index')