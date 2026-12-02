from rest_framework import serializers
from .models import ChatSession, ChatMessage, SketchEvaluation

import re

_MD_NOISE = re.compile(r'[#*_`>~]+')


def _plain_preview(text, limit=100):
    """Strip light Markdown so conversation previews read cleanly."""
    if not text:
        return ""
    text = re.sub(r'```.*?```', ' ', text, flags=re.S)
    text = re.sub(r'!\[[^\]]*\]\([^)]*\)', ' ', text)
    text = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', text)
    text = _MD_NOISE.sub('', text)
    text = re.sub(r'^\s*(?:[-\u2022]|\d+[.)])\s+', '', text, flags=re.M)
    text = re.sub(r'\s+', ' ', text).strip()
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(' ', 1)[0].rstrip() + '…'

class ChatMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatMessage
        fields = '__all__'
        read_only_fields = ('session', 'timestamp')

class ChatSessionListSerializer(serializers.ModelSerializer):
    message_count = serializers.SerializerMethodField()
    last_message = serializers.SerializerMethodField()

    class Meta:
        model = ChatSession
        fields = ('id', 'title', 'created_at', 'updated_at', 'message_count', 'last_message')

    def get_message_count(self, obj):
        return obj.messages.count()

    def get_last_message(self, obj):
        msg = obj.messages.last()
        return _plain_preview(msg.content) if msg else ""

class ChatSessionDetailSerializer(serializers.ModelSerializer):
    messages = ChatMessageSerializer(many=True, read_only=True)

    class Meta:
        model = ChatSession
        fields = ('id', 'title', 'created_at', 'updated_at', 'messages')

class ChatInputSerializer(serializers.Serializer):
    message = serializers.CharField()

class SketchEvaluationSerializer(serializers.ModelSerializer):
    class Meta:
        model = SketchEvaluation
        fields = '__all__'
        read_only_fields = ('user', 'created_at')