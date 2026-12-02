from rest_framework import serializers

from .models import SavedTutorial


class SavedTutorialSerializer(serializers.ModelSerializer):
    class Meta:
        model = SavedTutorial
        fields = '__all__'
        read_only_fields = ('user', 'created_at', 'updated_at')
