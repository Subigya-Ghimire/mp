import os
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.decorators import api_view, permission_classes
from django.shortcuts import get_object_or_404
from django.conf import settings
from .models import ChatSession, ChatMessage, SketchEvaluation
from .serializers import (
    ChatSessionListSerializer, ChatSessionDetailSerializer,
    ChatMessageSerializer, ChatInputSerializer, SketchEvaluationSerializer
)
from .services import (
    search_knowledge_base, get_ai_response, evaluate_sketch,
    analyze_reference_image, generate_drawing_tutorial, get_genai_client,
)
from .vision import compare_drawings
from uuid import uuid4
from PIL import Image as PILImage


def _save_upload(uploaded, subdir):
    """Store an uploaded image under MEDIA_ROOT with a collision-free name."""
    extension = os.path.splitext(uploaded.name)[1].lower() or '.png'
    if extension not in ('.png', '.jpg', '.jpeg', '.webp', '.bmp'):
        extension = '.png'
    filename = uuid4().hex + extension
    directory = os.path.join(settings.MEDIA_ROOT, subdir)
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, filename)
    with open(path, 'wb+') as destination:
        for chunk in uploaded.chunks():
            destination.write(chunk)
    return path, f'{subdir}/{filename}'

class SessionListCreateView(generics.ListCreateAPIView):
    permission_classes = (IsAuthenticated,)

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return ChatSessionListSerializer
        return ChatSessionListSerializer

    def get_queryset(self):
        return ChatSession.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

class SessionDetailView(generics.RetrieveAPIView):
    serializer_class = ChatSessionDetailSerializer
    permission_classes = (IsAuthenticated,)

    def get_queryset(self):
        return ChatSession.objects.filter(user=self.request.user)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def chat_message(request, pk):
    session = get_object_or_404(ChatSession, pk=pk, user=request.user)
    serializer = ChatInputSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user_message = serializer.validated_data['message']

    # Save user message
    user_msg = ChatMessage.objects.create(
        session=session,
        role='user',
        content=user_message
    )

    # RAG pipeline: search knowledge base, preferring the learner's level
    profile = getattr(request.user, 'profile', None)
    skill_level = getattr(profile, 'skill_level', None)
    retrieved_chunks = search_knowledge_base(user_message, level=skill_level)
    chunk_data = [
        {
            'id': c.id,
            'resource_id': c.resource_id,
            'kb_id': c.resource.kb_id,
            'title': c.resource.title,
            'difficulty': c.resource.difficulty_level,
            'content': c.content[:200],
        }
        for c in retrieved_chunks
    ]

    # Get AI response
    ai_response = get_ai_response(user_message, retrieved_chunks, skill_level)

    # Save assistant response
    assistant_msg = ChatMessage.objects.create(
        session=session,
        role='assistant',
        content=ai_response,
        retrieved_chunks=chunk_data
    )

    # Update session title if first message
    if session.messages.count() <= 2:
        session.title = user_message[:50] + ('...' if len(user_message) > 50 else '')
        session.save()

    return Response({
        'user_message': ChatMessageSerializer(user_msg).data,
        'assistant_message': ChatMessageSerializer(assistant_msg).data,
    })

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def evaluate_sketch_view(request):
    """Evaluate a sketch.

    With a ``reference`` image the comparison runs locally through OpenCV,
    including a weighted similarity score and numbered contour marks. Without
    one, the existing standalone sketch evaluation is used.
    """
    if 'image' not in request.FILES:
        return Response({'error': 'No drawing image provided.'}, status=status.HTTP_400_BAD_REQUEST)

    for field in ('image', 'reference'):
        uploaded = request.FILES.get(field)
        if not uploaded:
            continue
        if not uploaded.content_type or not uploaded.content_type.startswith('image/'):
            return Response({'error': f'{field.title()} must be an image file.'}, status=status.HTTP_400_BAD_REQUEST)
        if uploaded.size > 10 * 1024 * 1024:
            return Response({'error': f'{field.title()} image is too large (10 MB maximum).'}, status=status.HTTP_400_BAD_REQUEST)

    image_path, image_relative = _save_upload(request.FILES['image'], 'evaluations')
    exercise_title = (
        request.data.get('exercise_title') or request.data.get('exercise', '')
    )
    skill_level = request.data.get('skill_level', 'intermediate')
    if skill_level not in ('beginner', 'intermediate', 'advanced'):
        skill_level = 'intermediate'

    reference_relative = None
    comparison_image = None
    metrics = {}
    scoring_weights = {}
    reference_weights = {}
    mastery_targets = {}
    reference_match_score = None
    capture_diagnostics = {}
    marks = []
    analysis_details = {}
    engine = 'OpenCV (local)'

    reference_file = request.FILES.get('reference')
    if reference_file:
        reference_path, reference_relative = _save_upload(
            reference_file, 'comparisons/references'
        )
        try:
            result = compare_drawings(
                image_path, reference_path, exercise_title, skill_level
            )
        except Exception as exc:
            for path in (image_path, reference_path):
                if os.path.exists(path):
                    os.remove(path)
            return Response(
                {'error': str(exc) or 'Could not compare these images.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        comparison_image = result.get('comparison_image')
        metrics = result.get('metrics', {})
        scoring_weights = result.get('scoring_weights', {})
        reference_weights = result.get('reference_weights', {})
        mastery_targets = result.get('mastery_targets', {})
        reference_match_score = result.get('reference_match_score', 0)
        capture_diagnostics = result.get('capture_diagnostics', {})
        marks = result.get('marks', [])
        analysis_details = {
            'skill_level': skill_level,
            'reference_match_score': result.get('reference_match_score', 0),
            'mastery_targets': mastery_targets,
            'reference_weights': reference_weights,
            'human_variation': result.get('human_variation', {}),
            'capture': result.get('capture_diagnostics', {}),
            'alignment': result.get('alignment', {}),
            'scoring_weights': scoring_weights,
        }
        engine = result.get('engine', 'OpenCV (local)')
        payload = {
            'evaluation_result': result.get('feedback', ''),
            'overall_score': result.get('score', 0),
            'strengths': result.get('strengths', []),
            'improvements': result.get('improvements', []),
        }
    else:
        payload = evaluate_sketch(image_path, exercise_title, skill_level)
        engine = 'Gemini' if get_genai_client() else 'Sample'

    evaluation = SketchEvaluation.objects.create(
        user=request.user,
        original_image=image_relative,
        reference_image=reference_relative,
        comparison_image=comparison_image,
        metrics=metrics,
        marks=marks,
        analysis_details=analysis_details,
        evaluation_result=payload.get('evaluation_result', ''),
        overall_score=payload.get('overall_score', 0),
        strengths=payload.get('strengths', []),
        improvements=payload.get('improvements', []),
    )

    data = SketchEvaluationSerializer(evaluation, context={'request': request}).data
    data['engine'] = engine
    data['feedback'] = evaluation.evaluation_result
    data['score'] = evaluation.overall_score
    data['scoring_weights'] = scoring_weights
    data['reference_weights'] = reference_weights
    data['mastery_targets'] = mastery_targets
    data['reference_match_score'] = reference_match_score
    data['mastery_score'] = evaluation.overall_score if reference_relative else None
    data['capture_diagnostics'] = capture_diagnostics
    data['skill_level'] = skill_level
    return Response(data, status=status.HTTP_201_CREATED)

class EvaluationListView(generics.ListAPIView):
    serializer_class = SketchEvaluationSerializer
    permission_classes = (IsAuthenticated,)

    def get_queryset(self):
        return SketchEvaluation.objects.filter(user=self.request.user)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def analyze_image_view(request):
    if 'image' not in request.FILES:
        return Response({'error': 'No image provided'}, status=status.HTTP_400_BAD_REQUEST)

    image_file = request.FILES['image']
    image_path = os.path.join(settings.MEDIA_ROOT, 'analysis', image_file.name)
    os.makedirs(os.path.dirname(image_path), exist_ok=True)

    with open(image_path, 'wb+') as f:
        for chunk in image_file.chunks():
            f.write(chunk)

    # Analyze the image
    analysis_result = analyze_reference_image(image_path)

    return Response({'analysis_result': analysis_result}, status=status.HTTP_200_OK)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def analyze_reference_view(request):
    if 'image' not in request.FILES:
        return Response({'error': 'No image provided'}, status=status.HTTP_400_BAD_REQUEST)

    image_file = request.FILES['image']
    if not image_file.content_type or not image_file.content_type.startswith('image/'):
        return Response({'error': 'Please upload a valid image file.'}, status=status.HTTP_400_BAD_REQUEST)
    if image_file.size > 10 * 1024 * 1024:
        return Response({'error': 'Image is too large. Maximum size is 10 MB.'}, status=status.HTTP_400_BAD_REQUEST)

    skill_level = request.data.get('skill_level', 'beginner')
    if skill_level not in ('beginner', 'intermediate', 'advanced'):
        skill_level = 'beginner'

    filename = f"reference_{uuid4().hex}_{os.path.basename(image_file.name)}"
    image_path = os.path.join(settings.MEDIA_ROOT, 'references', filename)
    os.makedirs(os.path.dirname(image_path), exist_ok=True)
    with open(image_path, 'wb+') as destination:
        for chunk in image_file.chunks():
            destination.write(chunk)

    try:
        with PILImage.open(image_path) as checked:
            checked.verify()
    except Exception:
        os.remove(image_path)
        return Response({'error': 'The uploaded file is not a readable image.'}, status=status.HTTP_400_BAD_REQUEST)

    result = analyze_reference_image(image_path, skill_level)
    return Response({'skill_level': skill_level, **result}, status=status.HTTP_200_OK)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def generate_tutorial_view(request):
    if 'image' not in request.FILES:
        return Response({'error': 'No image provided'}, status=status.HTTP_400_BAD_REQUEST)

    image_file = request.FILES['image']
    if not image_file.content_type or not image_file.content_type.startswith('image/'):
        return Response({'error': 'Please upload a valid image file.'}, status=status.HTTP_400_BAD_REQUEST)
    if image_file.size > 10 * 1024 * 1024:
        return Response({'error': 'Image is too large. Maximum size is 10 MB.'}, status=status.HTTP_400_BAD_REQUEST)

    skill_level = request.data.get('skill_level', 'beginner')
    if skill_level not in ('beginner', 'intermediate', 'advanced'):
        skill_level = 'beginner'

    filename = f"tutorial_{uuid4().hex}_{os.path.basename(image_file.name)}"
    image_path = os.path.join(settings.MEDIA_ROOT, 'tutorials', filename)
    os.makedirs(os.path.dirname(image_path), exist_ok=True)
    with open(image_path, 'wb+') as destination:
        for chunk in image_file.chunks():
            destination.write(chunk)

    try:
        with PILImage.open(image_path) as checked:
            checked.verify()
    except Exception:
        os.remove(image_path)
        return Response({'error': 'The uploaded file is not a readable image.'}, status=status.HTTP_400_BAD_REQUEST)

    result = generate_drawing_tutorial(image_path, skill_level)
    return Response(result, status=status.HTTP_200_OK)