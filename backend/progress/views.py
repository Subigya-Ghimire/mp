from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.decorators import api_view, permission_classes
from django.utils import timezone
from datetime import timedelta
from .models import ActivityLog, Achievement, UserStats
from .serializers import ActivityLogSerializer, AchievementSerializer, UserStatsSerializer, DashboardSerializer
from learning.models import UserRoadmap

class UserStatsView(generics.RetrieveAPIView):
    serializer_class = UserStatsSerializer
    permission_classes = (IsAuthenticated,)

    def get_object(self):
        stats, created = UserStats.objects.get_or_create(user=self.request.user)
        return stats

class RecentActivityView(generics.ListAPIView):
    serializer_class = ActivityLogSerializer
    permission_classes = (IsAuthenticated,)

    def get_queryset(self):
        limit = self.request.query_params.get('limit', 20)
        return ActivityLog.objects.filter(user=self.request.user)[:int(limit)]

class AchievementListView(generics.ListAPIView):
    serializer_class = AchievementSerializer
    permission_classes = (IsAuthenticated,)

    def get_queryset(self):
        return Achievement.objects.filter(user=self.request.user)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def record_activity(request):
    activity_type = request.data.get('type') or request.data.get('activity_type')
    description = request.data.get('description') or request.data.get('lesson_title', '')

    if not activity_type:
        return Response({'error': 'activity_type is required'}, status=status.HTTP_400_BAD_REQUEST)

    activity = ActivityLog.objects.create(
        user=request.user,
        activity_type=activity_type,
        description=description
    )

    # Update user stats
    stats, _ = UserStats.objects.get_or_create(user=request.user)
    if activity_type == 'lesson_complete':
        stats.total_lessons_completed += 1
    elif activity_type == 'exercise_done':
        stats.total_exercises_done += 1
    elif activity_type == 'mentor_query':
        stats.total_mentor_queries += 1
    stats.save()

    return Response(ActivityLogSerializer(activity).data, status=status.HTTP_201_CREATED)

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def dashboard_view(request):
    stats, _ = UserStats.objects.get_or_create(user=request.user)
    recent = ActivityLog.objects.filter(user=request.user)[:10]
    achievements = Achievement.objects.filter(user=request.user)

    # Update streak
    today = timezone.now().date()
    if stats.last_active_date != today:
        if stats.last_active_date and (today - stats.last_active_date).days == 1:
            stats.streak_days += 1
        elif stats.last_active_date and (today - stats.last_active_date).days > 1:
            stats.streak_days = 1
        elif not stats.last_active_date:
            stats.streak_days = 1
        stats.last_active_date = today
        stats.save()

    # Roadmap summary for the dashboard "Continue Learning" card
    roadmap = (
        UserRoadmap.objects.filter(user=request.user, is_active=True)
        .prefetch_related('items__module')
        .first()
    )
    roadmap_data = None
    skill_scores = {}
    if roadmap:
        items = list(roadmap.items.select_related('module').order_by('order_index'))
        total = len(items)
        completed = sum(1 for i in items if i.status == 'completed')
        current = next((i for i in items if i.status == 'in_progress'), None)
        if current is None:
            current = next((i for i in items if i.status == 'pending'), None)
        roadmap_data = {
            'id': roadmap.id,
            'module_name': current.module.title if current else ('Roadmap complete' if items else 'No modules yet'),
            'progress': round(completed / total * 100) if total else 0,
            'completed': completed,
            'total': total,
        }

        # Derive a skill profile from roadmap module status
        skill_map = {
            'line': 'line_control',
            'ellipse': 'line_control',
            'perspective': 'perspective',
            'construct': 'composition',
            'shading': 'shading',
            'value': 'shading',
            'figure': 'anatomy',
            'anatomy': 'anatomy',
            'composition': 'composition',
        }
        buckets = {'perspective': [], 'shading': [], 'anatomy': [], 'line_control': [], 'composition': []}
        score_for = {'completed': 95, 'in_progress': 55, 'pending': 20}
        for item in items:
            title = item.module.title.lower()
            key = next((v for k, v in skill_map.items() if k in title), None)
            if key:
                buckets[key].append(score_for.get(item.status, 20))
        skill_scores = {k: (round(sum(v) / len(v)) if v else 0) for k, v in buckets.items() if v}

    # Lesson completions per week for the last four weeks (oldest first)
    now = timezone.now()
    lesson_history = {'labels': [], 'data': []}
    for week in range(3, -1, -1):
        end = now - timedelta(days=week * 7)
        start = end - timedelta(days=7)
        count = ActivityLog.objects.filter(
            user=request.user,
            activity_type='lesson_complete',
            timestamp__gte=start,
            timestamp__lt=end,
        ).count()
        lesson_history['labels'].append('Week ' + str(4 - week))
        lesson_history['data'].append(count)

    data = {
        'stats': UserStatsSerializer(stats).data,
        'recent_activity': ActivityLogSerializer(recent, many=True).data,
        'achievements': AchievementSerializer(achievements, many=True).data,
        'roadmap': roadmap_data,
        'skill_scores': skill_scores,
        'lesson_history': lesson_history,
    }
    return Response(data)