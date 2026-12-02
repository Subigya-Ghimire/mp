import os
from uuid import uuid4

from django.conf import settings
from PIL import Image
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from mentor.services import analyze_reference_image, generate_drawing_tutorial
from .models import SavedTutorial
from .serializers import SavedTutorialSerializer


class SavedTutorialViewSet(viewsets.ModelViewSet):
    serializer_class = SavedTutorialSerializer
    permission_classes = (IsAuthenticated,)

    def get_queryset(self):
        return SavedTutorial.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def generate_tutorial(request):
    image_file = request.FILES.get('image')
    if not image_file:
        return Response({'error': 'No image provided'}, status=status.HTTP_400_BAD_REQUEST)
    if not image_file.content_type or not image_file.content_type.startswith('image/'):
        return Response({'error': 'Please upload a valid image file.'}, status=status.HTTP_400_BAD_REQUEST)
    if image_file.size > 10 * 1024 * 1024:
        return Response({'error': 'Image is too large. Maximum size is 10 MB.'}, status=status.HTTP_400_BAD_REQUEST)

    skill_level = request.data.get('skill_level', 'beginner')
    if skill_level not in ('beginner', 'intermediate', 'advanced'):
        skill_level = 'beginner'

    filename = f'tutorial_{uuid4().hex}_{os.path.basename(image_file.name)}'
    image_path = os.path.join(settings.MEDIA_ROOT, 'tutorials', filename)
    os.makedirs(os.path.dirname(image_path), exist_ok=True)
    with open(image_path, 'wb+') as destination:
        for chunk in image_file.chunks():
            destination.write(chunk)

    try:
        with Image.open(image_path) as checked:
            checked.verify()
    except Exception:
        os.remove(image_path)
        return Response({'error': 'The uploaded file is not a readable image.'}, status=status.HTTP_400_BAD_REQUEST)

    analysis = analyze_reference_image(image_path, skill_level)
    tutorial = generate_drawing_tutorial(image_path, skill_level)
    saved = SavedTutorial.objects.create(
        user=request.user,
        title=tutorial.get('title', 'Personalized Drawing Tutorial'),
        skill_level=skill_level,
        reference_image=f'tutorials/{filename}',
        analysis=analysis,
        steps=tutorial.get('steps', []),
    )
    tutorial['id'] = saved.id
    return Response(tutorial, status=status.HTTP_201_CREATED)
