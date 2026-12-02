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

# Optional: google-generativeai
try:
    import google.generativeai as genai
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False

from dotenv import load_dotenv

load_dotenv()
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')

_embedder = None
_genai_model = None

def get_embedder():
    global _embedder
    if _embedder is None:
        if SENTENCE_TRANSFORMER_AVAILABLE:
            _embedder = SentenceTransformer('all-MiniLM-L6-v2')
        else:
            _embedder = 'unavailable'
    return _embedder if _embedder != 'unavailable' else None

def get_genai_model():
    global _genai_model
    if _genai_model is None and GEMINI_API_KEY and GENAI_AVAILABLE:
        genai.configure(api_key=GEMINI_API_KEY)
        _genai_model = genai.GenerativeModel('gemini-2.0-flash')
    return _genai_model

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

def search_knowledge_base(query, top_k=3):
    """Search the knowledge base for chunks relevant to the query."""
    from knowledge_base.models import ResourceChunk
    query_emb = generate_embedding(query)
    chunks = ResourceChunk.objects.exclude(embedding__isnull=True)
    scored = []
    for chunk in chunks:
        emb = chunk.embedding
        if emb:
            sim = _cosine_similarity(query_emb, emb)
            scored.append((sim, chunk))
    scored.sort(key=lambda x: -x[0])
    return [c for _, c in scored[:top_k]]

def get_ai_response(user_query, retrieved_chunks=None):
    """Get AI response using Gemini or fallback."""
    model = get_genai_model()
    if not model:
        return fallback_response(user_query)
    context = ""
    if retrieved_chunks:
        context = "Relevant educational content:\n" + "\n\n".join([c.content[:500] for c in retrieved_chunks])
    prompt = f"""You are AtelierAI, an AI art tutor. Help the user learn drawing fundamentals.
Answer questions about art techniques, provide guidance, and explain concepts clearly.

{context}

User question: {user_query}

Provide a helpful, educational response focused on art learning."""
    try:
        response = model.generate_content(prompt)
        return response.text
    except Exception as e:
        return fallback_response(user_query)

def evaluate_sketch(image_path, exercise_title=""):
    """Evaluate a drawing using Gemini Vision API or return sample feedback."""
    model = get_genai_model()
    if not model:
        return sample_evaluation()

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
Be constructive and encouraging. Focus on: proportions, perspective, shading, line quality, composition."""
        response = model.generate_content([prompt, img])
        text = response.text.strip()
        # Clean markdown code fences if present
        if text.startswith('```'):
            text = text.split('\n', 1)[1] if '\n' in text else text
            text = text.rsplit('```', 1)[0] if '```' in text else text
        result = json.loads(text.strip())
        return result
    except Exception:
        return sample_evaluation()

def sample_evaluation():
    """Return a sample evaluation for when AI is not available."""
    import random
    score = random.randint(60, 85)
    return {
        "overall_score": score,
        "evaluation_result": "Your drawing shows good effort! The basic structure is in place. Keep practicing to improve proportions and add more refined shading. Remember to identify your light source early and maintain consistent shadow placement throughout.",
        "strengths": [
            "Good overall composition and layout",
            "Clear effort in following the basic structure",
            "Proper use of basic shapes as foundation"
        ],
        "improvements": [
            "Work on consistent light source and shadow placement",
            "Practice smoother line quality — use ghosting technique",
            "Add more contrast between light and dark areas",
            "Refine proportions by measuring relationships between parts"
        ]
    }

def fallback_response(query):
    """Provide responses when Gemini API is unavailable."""
    query = query.lower()
    responses = {
        "perspective": "Perspective drawing creates the illusion of depth on a flat surface. Start with 1-point perspective: draw a horizon line, place a vanishing point on it, and draw all depth lines converging toward that point. Practice with simple boxes first before moving to 2-point and 3-point perspective. Remember: objects closer to the horizon appear smaller!",
        "shading": "Shading gives objects volume and realism. The key is identifying your light source first. Practice these techniques: 1) Hatching — parallel lines close together for darker values 2) Cross-hatching — overlapping lines at angles 3) Blending — smooth transitions using tissue or blending stumps 4) Stippling — dots placed closely for darker areas. Always use a range from light to dark!",
        "anatomy": "Figure drawing starts with understanding basic proportions. The average adult is about 7.5 heads tall. Use the 'line of action' to capture movement and flow. Build the figure using simple shapes: cylinders for limbs, spheres for joints, an egg shape for the ribcage, and a wedge for the pelvis. Gesture drawing daily will improve your figure work dramatically!",
        "line": "Line control is the most fundamental drawing skill. Practice these exercises daily: 1) Ghosting — hover your pen over the paper before drawing to build muscle memory 2) Draw from your shoulder, not your wrist 3) Superimposed lines — draw the same line multiple times 4) Straight lines of various lengths 5) Ellipses of various sizes. Consistency comes from deliberate practice!",
    }
    for key, resp in responses.items():
        if key in query:
            return resp
    return f"That's a great question about '{query}'! As a general tip: break down complex subjects into basic shapes (boxes, spheres, cylinders), establish your light source for shading, and practice regularly with warm-up exercises. Every master artist started with the fundamentals!"

def analyze_reference_image(image_path, skill_level="beginner"):
    """Analyze a reference image and return structured construction data."""
    model = get_genai_model()
    if not model:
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
        response = model.generate_content([prompt, img])
        text = response.text.strip()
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
    model = get_genai_model()

    if not model:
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
        response = model.generate_content([prompt, img])
        text = response.text.strip()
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