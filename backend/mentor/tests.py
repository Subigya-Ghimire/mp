import math
import tempfile
from pathlib import Path

import cv2
import numpy as np
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from .models import SketchEvaluation
from .services import sample_evaluation
from .vision import measure


class SketchComparisonTests(SimpleTestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix='atelier-cv-')
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)
        self.reference = self._circle('reference.png', radius=120)

    def _save(self, name, image):
        path = self.root / name
        self.assertTrue(cv2.imwrite(str(path), image))
        return str(path)

    def _circle(self, name, radius=120, center=(300, 300), thickness=3):
        image = np.full((600, 600, 3), 255, np.uint8)
        cv2.circle(image, center, radius, (0, 0, 0), thickness, cv2.LINE_AA)
        return self._save(name, image)

    def test_offline_standalone_mode_does_not_invent_a_score(self):
        result = sample_evaluation('beginner')
        self.assertEqual(result['overall_score'], 0)
        self.assertIn('cannot reliably score', result['evaluation_result'])
        self.assertIn('circles, boxes, and ovals', result['improvements'][0])

    def test_identical_sketch_scores_full_and_has_no_marks(self):
        same = self._circle('same.png')
        result = measure(same, self.reference)
        self.assertEqual(result['overall'], 100)
        self.assertEqual(result['marks'], [])

    def test_small_freehand_wobble_is_tolerated(self):
        rng = np.random.default_rng(42)
        angles = np.linspace(0, 2 * math.pi, 180, endpoint=False)
        radii = 120 * (1 + 0.025 * np.sin(5 * angles) + rng.normal(0, 0.006, len(angles)))
        points = np.stack([
            300 + radii * np.cos(angles) + 7,
            300 + radii * np.sin(angles) - 4,
        ], axis=1).astype(np.int32)
        image = np.full((600, 600, 3), 255, np.uint8)
        for index in range(len(points)):
            cv2.line(image, tuple(points[index]), tuple(points[(index + 1) % len(points)]),
                     (0, 0, 0), 2, cv2.LINE_AA)
        path = self._save('freehand-circle.png', image)

        result = measure(path, self.reference)
        self.assertGreaterEqual(result['overall'], 90)
        self.assertFalse(result['human_variation']['waviness_penalized'])
        self.assertEqual(result['marks'], [])

    def test_different_silhouette_gets_lower_score_and_numbered_marks(self):
        image = np.full((600, 600, 3), 255, np.uint8)
        cv2.rectangle(image, (180, 180), (420, 420), (0, 0, 0), 4, cv2.LINE_AA)
        path = self._save('square.png', image)

        result = measure(path, self.reference)
        self.assertLess(result['reference_match_score'], 70)
        self.assertTrue(result['marks'])
        self.assertEqual([mark['number'] for mark in result['marks']],
                         list(range(1, len(result['marks']) + 1)))
        self.assertTrue(all(mark['position'] for mark in result['marks']))

    def test_missing_interior_features_reduce_score_and_get_specific_feedback(self):
        reference = np.full((600, 600, 3), 255, np.uint8)
        cv2.circle(reference, (300, 300), 120, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.line(reference, (270, 270), (290, 290), (0, 0, 0), 2, cv2.LINE_AA)
        cv2.line(reference, (330, 270), (310, 290), (0, 0, 0), 2, cv2.LINE_AA)
        cv2.ellipse(reference, (300, 320), (38, 18), 0, 0, 180,
                    (0, 0, 0), 2, cv2.LINE_AA)
        reference_path = self._save('detailed-reference.png', reference)
        plain = np.full((600, 600, 3), 255, np.uint8)
        cv2.circle(plain, (300, 300), 120, (0, 0, 0), 3, cv2.LINE_AA)
        plain_path = self._save('plain-sketch.png', plain)

        result = measure(plain_path, reference_path)
        from .vision import build_feedback
        feedback = build_feedback(result, 'face practice')['feedback'].lower()
        self.assertLess(result['scores']['internal_detail'], 0.2)
        self.assertTrue(any(mark['category'] == 'interior detail' for mark in result['marks']))
        self.assertIn('interior', feedback)
        self.assertIn('construction lines', feedback)

    def test_tonal_difference_gets_shading_recommendation(self):
        reference = np.full((600, 600, 3), 255, np.uint8)
        cv2.circle(reference, (300, 300), 120, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.ellipse(reference, (270, 300), (42, 80), 0, 0, 360,
                    (165, 165, 165), -1, cv2.LINE_AA)
        reference_path = self._save('shaded-reference.png', reference)
        submission = np.full((600, 600, 3), 255, np.uint8)
        cv2.circle(submission, (300, 300), 120, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.ellipse(submission, (270, 300), (42, 80), 0, 0, 360,
                    (225, 225, 225), -1, cv2.LINE_AA)
        submission_path = self._save('lightly-shaded-sketch.png', submission)

        result = measure(submission_path, reference_path)
        from .vision import build_feedback
        feedback = build_feedback(result, 'sphere shading')['feedback'].lower()
        self.assertLess(result['scores']['tone'], 0.82)
        self.assertIn('value pattern differs', feedback)
        self.assertIn('lightest area', feedback)

    def test_small_camera_rotation_is_aligned_without_hiding_shape_errors(self):
        reference = np.full((600, 600, 3), 255, np.uint8)
        points = np.array([[300, 160], [430, 410], [300, 350], [170, 410]], np.int32)
        cv2.polylines(reference, [points], True, (0, 0, 0), 5, cv2.LINE_AA)
        reference_path = self._save('asymmetric-reference.png', reference)
        transform = cv2.getRotationMatrix2D((300, 300), 8, 1.0)
        rotated = cv2.warpAffine(reference, transform, (600, 600),
                                 borderValue=(255, 255, 255))
        rotated_path = self._save('asymmetric-rotated.png', rotated)

        result = measure(rotated_path, reference_path)
        self.assertTrue(result['alignment']['applied'])
        self.assertGreaterEqual(result['overall'], 90)

    def test_bright_color_pencil_is_not_lost_by_grayscale_thresholding(self):
        # Lightly tinted paper should not become foreground when detecting color pencil.
        colored = np.full((600, 600, 3), (190, 220, 245), np.uint8)
        cv2.circle(colored, (300, 300), 120, (0, 140, 255), 3, cv2.LINE_AA)
        path = self._save('color-pencil-circle.png', colored)
        result = measure(path, self.reference)
        self.assertGreaterEqual(result['reference_match_score'], 90)
        self.assertEqual(result['marks'], [])

    def test_pencil_touching_photo_margin_is_not_compared_as_artwork(self):
        image = np.full((600, 600, 3), 255, np.uint8)
        cv2.circle(image, (300, 300), 120, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.line(image, (5, 135), (5, 465), (0, 145, 245), 10, cv2.LINE_AA)
        path = self._save('circle-with-pencil-at-edge.png', image)

        result = measure(path, self.reference)
        self.assertEqual(result['submission']['margin_objects_removed'], 1)
        self.assertGreaterEqual(result['reference_match_score'], 90)
        self.assertEqual(result['marks'], [])

    def test_perspective_notebook_photo_filters_rules_and_ignores_desk_pencil(self):
        page = np.full((560, 500, 3), 248, np.uint8)
        for y in range(25, 550, 32):
            cv2.line(page, (0, y), (499, y), (210, 210, 210), 1, cv2.LINE_AA)
        cv2.circle(page, (250, 280), 112, (30, 30, 30), 3, cv2.LINE_AA)

        photo = np.full((620, 600, 3), 105, np.uint8)
        source_quad = np.array([[0, 0], [499, 0], [499, 559], [0, 559]], np.float32)
        page_quad = np.array([[80, 35], [548, 64], [525, 580], [48, 545]], np.float32)
        transform = cv2.getPerspectiveTransform(source_quad, page_quad)
        warped_page = cv2.warpPerspective(page, transform, (600, 620),
                                          flags=cv2.INTER_CUBIC)
        page_mask = cv2.warpPerspective(np.full((560, 500), 255, np.uint8),
                                        transform, (600, 620)) > 0
        photo[page_mask] = warped_page[page_mask]
        # An isolated colored pencil beside the page should not become part of the drawing.
        cv2.line(photo, (22, 170), (50, 450), (0, 180, 240), 12, cv2.LINE_AA)
        photo_path = self._save('ruled-perspective-photo.png', photo)

        result = measure(photo_path, self.reference, 'beginner')
        self.assertTrue(result['submission']['page_detected'])
        self.assertGreaterEqual(result['submission']['ruled_lines_removed']['horizontal'], 10)
        self.assertGreaterEqual(result['reference_match_score'], 90)
        self.assertEqual(result['marks'], [])
        self.assertFalse(result['capture']['page_metrics_comparable'])
        self.assertNotIn('page_scale', result['scored_keys'])
        self.assertTrue(result['capture']['notes'])

    def test_level_selection_changes_tolerance_and_rubric(self):
        oval = np.full((600, 600, 3), 255, np.uint8)
        cv2.ellipse(oval, (300, 300), (138, 120), 0, 0, 360,
                    (0, 0, 0), 3, cv2.LINE_AA)
        oval_path = self._save('oval.png', oval)

        beginner = measure(oval_path, self.reference, 'beginner')
        advanced = measure(oval_path, self.reference, 'advanced')
        self.assertEqual(beginner['human_variation']['freehand_tolerance_pixels'], 10)
        self.assertEqual(advanced['human_variation']['freehand_tolerance_pixels'], 10)
        self.assertEqual(beginner['reference_match_score'], advanced['reference_match_score'])
        self.assertNotEqual(beginner['weights'], advanced['weights'])
        self.assertAlmostEqual(sum(beginner['weights'].values()), 1.0)
        self.assertAlmostEqual(sum(advanced['weights'].values()), 1.0)
        self.assertGreaterEqual(beginner['overall'] - advanced['overall'], 5)

    def test_page_scale_and_position_affect_score(self):
        same = self._circle('same-page.png')
        shifted = self._circle('shifted.png', center=(365, 300))
        smaller = self._circle('smaller.png', radius=85)

        baseline = measure(same, self.reference)['overall']
        shifted_result = measure(shifted, self.reference)
        smaller_result = measure(smaller, self.reference)
        self.assertLess(shifted_result['scores']['page_placement'], 1.0)
        self.assertLess(smaller_result['scores']['page_scale'], 1.0)
        self.assertLess(shifted_result['overall'], baseline)
        self.assertLess(smaller_result['overall'], baseline)

    def test_light_drawing_on_dark_canvas_is_compared_not_treated_as_background(self):
        reference = np.zeros((600, 600, 3), np.uint8)
        cv2.circle(reference, (300, 300), 120, (245, 245, 245), 4, cv2.LINE_AA)
        reference_path = self._save('dark-canvas-reference.png', reference)
        submission = np.zeros((600, 600, 3), np.uint8)
        cv2.rectangle(submission, (180, 180), (420, 420), (245, 245, 245), 4, cv2.LINE_AA)
        submission_path = self._save('dark-canvas-square.png', submission)

        result = measure(submission_path, reference_path)
        self.assertLess(result['reference_match_score'], 70)
        self.assertTrue(result['marks'])


class SketchEvaluationApiTests(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix='atelier-media-')
        self.addCleanup(self.temp_dir.cleanup)
        media_override = override_settings(MEDIA_ROOT=self.temp_dir.name)
        media_override.enable()
        self.addCleanup(media_override.disable)
        self.user = get_user_model().objects.create_user(
            username='vision-test-user', password='test-password'
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    @staticmethod
    def _png(image):
        success, encoded = cv2.imencode('.png', image)
        if not success:
            raise AssertionError('Could not encode test image.')
        return encoded.tobytes()

    def test_comparison_api_persists_score_metrics_and_numbered_marks(self):
        reference = np.full((300, 300, 3), 255, np.uint8)
        cv2.circle(reference, (150, 150), 70, (0, 0, 0), 3, cv2.LINE_AA)
        submission = np.full((300, 300, 3), 255, np.uint8)
        cv2.rectangle(submission, (80, 80), (220, 220), (0, 0, 0), 4, cv2.LINE_AA)
        response = self.client.post('/api/mentor/evaluate-sketch/', {
            'exercise': 'circle practice',
            'skill_level': 'beginner',
            'image': SimpleUploadedFile('sketch.png', self._png(submission), 'image/png'),
            'reference': SimpleUploadedFile('reference.png', self._png(reference), 'image/png'),
        }, format='multipart')

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['engine'], 'OpenCV (local)')
        self.assertEqual(response.data['skill_level'], 'beginner')
        self.assertEqual(response.data['analysis_details']['skill_level'], 'beginner')
        self.assertEqual(response.data['score'], response.data['overall_score'])
        self.assertEqual(response.data['mastery_score'], response.data['overall_score'])
        self.assertIsNotNone(response.data['reference_match_score'])
        self.assertIn('Overall shape', response.data['metrics'])
        self.assertEqual(sum(response.data['scoring_weights'].values()), 100)
        self.assertTrue(response.data['marks'])
        self.assertIn('human_variation', response.data['analysis_details'])
        saved = SketchEvaluation.objects.get(pk=response.data['id'])
        self.assertEqual(saved.marks, response.data['marks'])
        self.assertTrue(saved.comparison_image.name)
