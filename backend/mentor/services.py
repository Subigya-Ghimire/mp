import os
import json
import math
import random

# Optional: sentence-transformers (heavy ML package)
try:
    from sentence_transformers import SentenceTransformer
    SENTENCE_TRANSFORMER_AVAILABLE = True
except ImportError:
    SENTENCE_TRANSFORMER_AVAILABLE = False

# Optional: google-genai (current Google Gemini SDK)
try:
    from google import genai
    from google.genai import types as genai_types
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False

from dotenv import load_dotenv

load_dotenv()
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')
# `-lite` models are the most reliable under load; set GEMINI_MODEL to a larger
# model (e.g. gemini-3.8-flash) if you prefer quality over availability.
GEMINI_MODEL = os.getenv('GEMINI_MODEL', 'gemini-3.5-flash-lite')
GEMINI_FALLBACK_MODELS = [
    name.strip()
    for name in os.getenv(
        'GEMINI_FALLBACK_MODELS', 'gemini-3.1-flash-lite'
    ).split(',')
    if name.strip()
]
GEMINI_TIMEOUT_MS = int(os.getenv('GEMINI_TIMEOUT_MS', '30000'))

# Minimum cosine similarity for a knowledge-base chunk to count as an answer.
# Below this the RAG store is treated as having no relevant material and the
# mentor answers from Gemini's general knowledge instead.
RAG_MIN_SCORE = float(os.getenv('RAG_MIN_SCORE', '0.35'))

_embedder = None
_genai_client = None

def get_embedder():
    global _embedder
    if _embedder is None:
        if SENTENCE_TRANSFORMER_AVAILABLE:
            _embedder = SentenceTransformer('all-MiniLM-L6-v2')
        else:
            _embedder = 'unavailable'
    return _embedder if _embedder != 'unavailable' else None

def get_genai_client():
    """Return a configured Gemini client, or None when AI is unavailable."""
    global _genai_client
    if _genai_client is None and GEMINI_API_KEY and GENAI_AVAILABLE:
        _genai_client = genai.Client(
            api_key=GEMINI_API_KEY,
            http_options=genai_types.HttpOptions(timeout=GEMINI_TIMEOUT_MS),
        )
    return _genai_client

def _should_try_next_model(exc):
    """Auth/validation errors will not be fixed by another model."""
    code = getattr(exc, 'code', None)
    if isinstance(code, int):
        return code not in (400, 401, 403)
    text = str(exc).lower()
    return not any(marker in text for marker in (
        'api key not valid', 'api_key_invalid', 'unauthenticated',
        'permission_denied', 'invalid_argument',
    ))

def generate_content(contents):
    """Ask Gemini, retrying with fallback models on overload/retired models.

    Returns the SDK response, or None when no Gemini client is configured.
    Raises the last error if every candidate model fails.
    """
    client = get_genai_client()
    if not client:
        return None

    candidates = []
    for name in [GEMINI_MODEL] + GEMINI_FALLBACK_MODELS:
        if name and name not in candidates:
            candidates.append(name)

    last_error = None
    for name in candidates:
        try:
            return client.models.generate_content(model=name, contents=contents)
        except Exception as exc:  # noqa: BLE001 - inspect and try the next model
            last_error = exc
            if not _should_try_next_model(exc):
                break
    if last_error:
        raise last_error
    return None

def generate_embedding(text):
    """Generate embedding vector for text. Falls back to a simple hash-based vector."""
    embedder = get_embedder()
    if embedder:
        return embedder.encode(text).tolist()
    # Simple fallback: create a deterministic vector from the text hash.
    # This is NOT semantically meaningful but allows the system to function.
    rng = random.Random(hash(text) % (2**31))
    return [rng.random() for _ in range(384)]

def _cosine_similarity(a, b):
    """Pure-Python cosine similarity (avoids a hard numpy dependency)."""
    if not a or not b:
        return 0.0
    dot = norm_a = norm_b = 0.0
    for x, y in zip(a, b):
        dot += x * y
        norm_a += x * x
        norm_b += y * y
    denom = math.sqrt(norm_a) * math.sqrt(norm_b)
    return dot / (denom + 1e-10) if denom else 0.0

def search_knowledge_base(query, top_k=3, level=None, min_score=None):
    """Search the knowledge base for chunks relevant to the query.

    Only chunks at or above ``min_score`` (cosine similarity, default
    ``RAG_MIN_SCORE``) are returned, so an empty list means the corpus has no
    good answer and the caller should fall back to the general AI model.

    ``level`` (beginner/intermediate/advanced) gives entries at that level a
    small ranking bonus, but does not hide better matches from other levels.
    """
    from knowledge_base.models import ResourceChunk
    threshold = RAG_MIN_SCORE if min_score is None else min_score
    query_emb = generate_embedding(query)
    chunks = ResourceChunk.objects.exclude(embedding__isnull=True).select_related(
        'resource', 'resource__category'
    )
    scored = []
    for chunk in chunks:
        emb = chunk.embedding
        if not emb or len(emb) != len(query_emb):
            continue
        sim = _cosine_similarity(query_emb, emb)
        if sim < threshold:
            continue
        bonus = 0.0
        if level in ('beginner', 'intermediate', 'advanced'):
            if chunk.resource.difficulty_level == level:
                bonus = 0.05
            elif chunk.resource.difficulty_level == 'all':
                bonus = 0.025
        scored.append((sim + bonus, chunk))
    scored.sort(key=lambda x: -x[0])
    return [c for _, c in scored[:top_k]]

def get_ai_response(user_query, retrieved_chunks=None, skill_level=None):
    """Answer with Gemini, using knowledge-base context when it has a match.

    Retrieval only returns chunks above the relevance threshold, so an empty
    ``retrieved_chunks`` means the corpus cannot answer the question. In that
    case Gemini is asked to answer from general knowledge instead of the local
    fallback text. Without a Gemini key the local fallback is used.

    Replies are Markdown with a consistent teaching structure so the chat UI
    can render them cleanly.
    """
    client = get_genai_client()
    if not client:
        return fallback_response(user_query, retrieved_chunks, skill_level)

    if retrieved_chunks:
        context = (
            "Reference material from the Atelier art library:\n"
            + "\n\n".join(c.content[:900] for c in retrieved_chunks)
        )
        guidance = (
            "Use the reference material above as your main source. You may add "
            "brief general tips, but do not contradict it."
        )
    else:
        context = ""
        guidance = (
            "The library has no entry that answers this question, so answer from "
            "your general knowledge of art teaching. If the question is unrelated "
            "to art or drawing, briefly redirect the learner to art topics."
        )

    if skill_level in ('beginner', 'intermediate', 'advanced'):
        level_line = (
            f"The learner is at {skill_level} level; match your vocabulary and "
            "the difficulty of the practice suggestion to that level."
        )
    else:
        level_line = "Assume the learner is a motivated beginner."

    prompt = f"""You are AtelierAI, a warm, encouraging art tutor. You teach drawing
fundamentals clearly and practically, and you never overwhelm the learner.

{level_line}

{context}

{guidance}

Write the answer in Markdown using this structure:
- Open with 1-2 sentences that answer the question directly. Do not start with a heading.
- Use short "###" section headings only when the answer has distinct parts.
- Use numbered lists for step-by-step processes and bullet lists for tips or examples.
- Bold key terms with **double asterisks** and keep paragraphs to 1-3 sentences.
- Aim for roughly 120-220 words unless the learner asks for depth.
- Finish with one short, concrete practice suggestion on its own line, starting with "**Try this:**".
- Use Markdown only: headings, bold, italics, lists and inline code. No tables, code blocks, images or HTML.
- Never mention the library, retrieved context, or that you are an AI model.

Learner's question: {user_query}
"""
    try:
        response = generate_content(prompt)
        text = (response.text or '').strip()
        return text or fallback_response(user_query, retrieved_chunks, skill_level)
    except Exception:
        return fallback_response(user_query, retrieved_chunks, skill_level)

def evaluate_sketch(image_path, exercise_title="", skill_level='intermediate'):
    """Evaluate a drawing using the selected learner level or sample feedback."""
    skill_level = skill_level if skill_level in ('beginner', 'intermediate', 'advanced') else 'intermediate'
    level_guidance = {
        'beginner': 'Focus mainly on simple shapes, basic proportions, clear construction, and one light source. Be encouraging and give one or two achievable corrections.',
        'intermediate': 'Check construction, proportion, contour accuracy, perspective, and value grouping. Give specific next steps.',
        'advanced': 'Assess nuanced proportion, structure, perspective, edge hierarchy, anatomy where relevant, and controlled tonal transitions. Give precise, technically useful corrections.',
    }[skill_level]
    client = get_genai_client()
    if not client:
        return sample_evaluation(skill_level)

    try:
        import PIL.Image
        img = PIL.Image.open(image_path)
        prompt = f"""You are an art teacher evaluating a student's drawing of: {exercise_title}
Analyze the drawing and provide feedback in JSON format:
{{
  "overall_score": (0-100),
  "evaluation_result": "detailed feedback paragraph",
  "strengths": ["strength1", "strength2", ...],
  "improvements": ["improvement1", "improvement2", ...]
}}
Be constructive and encouraging. Focus on: proportions, perspective, shading, line quality, composition.
Learner level: {skill_level}. {level_guidance}"""
        response = generate_content([prompt, img])
        text = (response.text or '').strip()
        # Clean markdown code fences if present
        if text.startswith('```'):
            text = text.split('\n', 1)[1] if '\n' in text else text
            text = text.rsplit('```', 1)[0] if '```' in text else text
        result = json.loads(text.strip())
        return result
    except Exception:
        return sample_evaluation(skill_level)

def sample_evaluation(skill_level='intermediate'):
    """Do not fabricate an image score when no vision model/reference is available."""
    skill_level = skill_level if skill_level in ('beginner', 'intermediate', 'advanced') else 'intermediate'
    next_step = {
        'beginner': 'Start with circles, boxes, and ovals; check the large proportions before adding details.',
        'intermediate': 'Check the construction lines, contour placement, and value grouping against a reference.',
        'advanced': 'Review landmark spacing, edge hierarchy, and tonal transitions against a reference.',
    }[skill_level]
    return {
        "overall_score": 0,
        "evaluation_result": (
            f"Offline {skill_level} evaluation cannot reliably score a drawing on its own. "
            "Upload a reference image to get the local OpenCV comparison score, marked differences, "
            "and level-adjusted recommendations."
        ),
        "strengths": [],
        "improvements": [next_step],
    }

def fallback_response(query, retrieved_chunks=None, skill_level=None):
    """Local answer used when Gemini is unavailable.

    Uses retrieved knowledge-base chunks when the library had a match, then a
    keyword answer, then a general tip. All replies are Markdown so the chat UI
    renders them consistently with Gemini's answers.
    """
    grounded = _grounded_response(retrieved_chunks)
    if grounded:
        return grounded

    query_l = query.lower()
    responses = {
        "perspective": (
            "Perspective is how you create the illusion of depth on a flat page. "
            "Start simple and build up.\n\n"
            "### One-point perspective\n"
            "1. Draw a horizon line across the page.\n"
            "2. Place a vanishing point on it.\n"
            "3. Draw depth lines from your shapes toward that point.\n"
            "4. Keep verticals vertical and horizontals horizontal.\n\n"
            "### Practice order\n"
            "- Boxes first, then rooms and streets.\n"
            "- Move to two-point once boxes feel easy.\n"
            "- Objects nearer the horizon appear smaller.\n\n"
            "**Try this:** Draw five boxes at different distances along one street, all connected to the same vanishing point."
        ),
        "shading": (
            "Shading gives flat shapes volume. Choose one light source and stay "
            "consistent with it.\n\n"
            "### Core techniques\n"
            "- **Hatching:** parallel lines, closer together for darker values.\n"
            "- **Cross-hatching:** overlapping sets of lines at an angle.\n"
            "- **Blending:** smooth transitions with a tissue or blending stump.\n"
            "- **Stippling:** dots, denser where the shadow is deepest.\n\n"
            "### Order of work\n"
            "1. Mark the highlight and leave it as bare paper.\n"
            "2. Shade the mid-tones first.\n"
            "3. Build the core shadow on the side away from the light.\n"
            "4. Add reflected light and a soft cast shadow.\n\n"
            "**Try this:** Shade a sphere with only three values — light, mid-tone and core shadow — before blending anything."
        ),
        "anatomy": (
            "Figure drawing starts with proportion and gesture, not detail.\n\n"
            "### Proportions\n"
            "- An average adult is about **7.5 heads** tall.\n"
            "- Use the **line of action** to capture the pose before adding mass.\n\n"
            "### Build the body\n"
            "1. Draw the line of action and the ribcage and pelvis as simple forms.\n"
            "2. Add limbs as cylinders with spheres for the joints.\n"
            "3. Check the head-to-body ratio before refining contours.\n"
            "4. Add anatomy and clothing details last.\n\n"
            "**Try this:** Make three two-minute gesture drawings from life or photos, focusing only on the line of action."
        ),
        "line": (
            "Line control is the most fundamental drawing skill, and it improves "
            "quickly with short daily drills.\n\n"
            "### Warm-up drills\n"
            "1. **Ghosting:** hover the pencil along the line before committing.\n"
            "2. Draw from the shoulder, not the wrist.\n"
            "3. Draw straight lines of different lengths in one motion.\n"
            "4. Fill a page with ellipses of different sizes.\n"
            "5. Overdraw the same line to build muscle memory.\n\n"
            "**Try this:** Spend five minutes on ghosted straight lines and ellipses before your next drawing."
        ),
    }
    for key, response in responses.items():
        if key in query_l:
            return response

    return (
        "Great question. Here is a reliable way to approach any new subject.\n\n"
        "### Build from simple forms\n"
        "1. Break the subject into boxes, spheres and cylinders.\n"
        "2. Check proportions before adding any detail.\n"
        "3. Choose one light source and shade the big forms first.\n"
        "4. Refine edges and add details last.\n\n"
        "**Try this:** Spend five minutes drawing the subject as three simple shapes before starting the final drawing."
    )


def _grounded_response(retrieved_chunks, max_chunks=2, max_chars=900):
    """Compose a Markdown answer from the top retrieved library chunks."""
    if not retrieved_chunks:
        return None

    parts = []
    for index, chunk in enumerate(retrieved_chunks[:max_chunks]):
        text = (getattr(chunk, 'content', '') or '').strip()
        if not text:
            continue
        if len(text) > max_chars:
            text = text[:max_chars].rsplit(' ', 1)[0].rstrip() + '…'
        title = getattr(getattr(chunk, 'resource', None), 'title', '') or 'Atelier art library'
        if index == 0:
            parts.append(f"### {title}\n\n{text}")
        else:
            parts.append(f"**Related:** {title}\n\n{text}")

    if not parts:
        return None

    return (
        "\n\n".join(parts)
        + "\n\n**Try this:** Pick one idea above and spend ten minutes on a small "
          "practice drawing, then ask a follow-up for a step-by-step breakdown."
    )

def analyze_reference_image(image_path, skill_level="beginner"):
    """Analyze a reference image and return structured construction data."""
    client = get_genai_client()
    if not client:
        return {
            "subject": "Reference subject",
            "components": ["main silhouette", "major proportions", "small details"],
            "basic_shapes": ["circle", "rectangle", "triangle"],
            "construction_structure": "Start with the largest silhouette, then divide it into simple geometric forms.",
            "complexity": "medium",
            "confidence": "fallback",
        }

    try:
        import PIL.Image
        img = PIL.Image.open(image_path)
        prompt = f"""Analyze this drawing reference for a {skill_level} artist.
Return ONLY valid JSON with this exact structure:
{{
  "subject": "short subject name",
  "components": ["major visible components"],
  "basic_shapes": ["simple geometric shapes used for construction"],
  "construction_structure": "clear sequence for breaking the subject into forms",
  "complexity": "beginner|intermediate|advanced",
  "confidence": "high|medium|low"
}}
Do not use markdown code fences."""
        response = generate_content([prompt, img])
        text = (response.text or '').strip()
        if text.startswith('```'):
            text = text.split('\n', 1)[1].rsplit('```', 1)[0]
        result = json.loads(text.strip())
        result.setdefault("subject", "Reference subject")
        result.setdefault("components", [])
        result.setdefault("basic_shapes", [])
        result.setdefault("construction_structure", "")
        result.setdefault("complexity", skill_level)
        result.setdefault("confidence", "medium")
        return result
    except Exception:
        return analyze_reference_image.__defaults__ if False else {
            "subject": "Reference subject",
            "components": ["main silhouette", "major proportions", "small details"],
            "basic_shapes": ["circle", "rectangle", "triangle"],
            "construction_structure": "Start with the largest silhouette, then divide it into simple geometric forms.",
            "complexity": "medium",
            "confidence": "fallback",
        }


def generate_drawing_tutorial(image_path, skill_level="beginner"):
    """Generate a structured, sequential drawing tutorial as JSON."""
    analysis = analyze_reference_image(image_path, skill_level)
    client = get_genai_client()

    if not client:
        steps = [
            {"step": 1, "title": "Observe and set proportions", "instruction": "Lightly mark the overall width and height, then place the main silhouette.", "shapes": ["bounding box", "center line"]},
            {"step": 2, "title": "Build with simple shapes", "instruction": "Replace the main components with circles, ellipses, cylinders, boxes, or triangles.", "shapes": analysis.get("basic_shapes", ["circle", "rectangle"])},
            {"step": 3, "title": "Connect and refine", "instruction": "Connect the simple forms and refine the shared edges into recognizable contours.", "shapes": ["contour lines", "shared edges"]},
            {"step": 4, "title": "Add value and finish", "instruction": "Locate the light source, add shadows first, then finish with highlights and details.", "shapes": ["shadow families", "highlights"]},
        ]
        return {"title": f"Drawing {analysis.get('subject', 'the Reference')}", "skill_level": skill_level, "estimated_duration": "20-30 minutes", "analysis": analysis, "steps": steps}

    try:
        import PIL.Image
        img = PIL.Image.open(image_path)
        prompt = f"""Create a drawing tutorial for a {skill_level} artist using this reference.
Image analysis: {json.dumps(analysis)}
Return ONLY valid JSON:
{{
  "title": "tutorial title",
  "skill_level": "{skill_level}",
  "estimated_duration": "duration",
  "analysis": {json.dumps(analysis)},
  "steps": [
    {{"step": 1, "title": "step title", "instruction": "specific action", "shapes": ["shapes or drawing operations"]}}
  ]
}}
Generate 4-8 appropriate steps. Be explicit and sequential. Do not use markdown."""
        response = generate_content([prompt, img])
        text = (response.text or '').strip()
        if text.startswith('```'):
            text = text.split('\n', 1)[1].rsplit('```', 1)[0]
        result = json.loads(text.strip())
        result.setdefault("analysis", analysis)
        result.setdefault("steps", [])
        return result
    except Exception:
        return generate_drawing_tutorial(image_path, "beginner") if False else {
            "title": f"Drawing {analysis.get('subject', 'the Reference')}",
            "skill_level": skill_level,
            "estimated_duration": "20-30 minutes",
            "analysis": analysis,
            "steps": [{"step": 1, "title": "Observe proportions", "instruction": "Mark the overall width and height, then divide the reference into major parts.", "shapes": ["bounding box"]}],
        }