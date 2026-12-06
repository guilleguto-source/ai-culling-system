"""
Test compatibility of DetectedFace and scene_classifier.
Ensures 'DetectedFace' exposes bbox_xywh and bbox_xyxy and classify_scene
does not throw AttributeError.
"""
import numpy as np
from services.face_engine_adapter import DetectedFace
from services.scene_classifier import classify_scene, SceneType


def test_detected_face_properties():
    face = DetectedFace(
        bbox=[10, 20, 100, 150],
        confidence=0.95,
        landmarks=[[15, 25], [35, 25], [25, 40], [20, 60], [30, 60]],
        embedding=np.zeros(512, dtype=np.float32),
    )
    assert face.bbox == [10, 20, 100, 150]
    assert face.bbox_xywh == [10, 20, 100, 150]
    assert face.bbox_xyxy == [10, 20, 110, 170]


def test_classify_scene_with_detected_face():
    face = DetectedFace(
        bbox=[50, 50, 200, 200],
        confidence=0.98,
        landmarks=[[60, 60], [80, 60], [70, 80], [65, 100], [75, 100]],
        embedding=np.zeros(512, dtype=np.float32),
    )

    class MockDetector:
        def analyze(self, img_bgr):
            return [face]

    img_rgb = np.zeros((600, 800, 3), dtype=np.uint8)
    res = classify_scene(img_rgb, face_detector=MockDetector())

    assert res.scene_type == SceneType.PORTRAIT
    assert len(res.face_bboxes) == 1
    assert res.face_bboxes[0] == [50, 50, 200, 200]
