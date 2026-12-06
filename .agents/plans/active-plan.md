# Plan de Corrección: AttributeError 'DetectedFace' object has no attribute 'bbox_xywh'

## 1. Causa Raíz
Durante la ejecución del culling, el detector facial (`FaceEngineAdapter`) retorna instancias de `DetectedFace`, las cuales exponen el atributo `bbox` (`[x, y, w, h]`), pero carecen de la propiedad `bbox_xywh` y `bbox_xyxy` que sí posee el objeto nativo `uniface.Face`.
Al ejecutarse `classify_scene` en `backend/services/scene_classifier.py` (línea 67):
`x, y, fw, fh = face.bbox_xywh`
Se disparaba la excepción:
`AttributeError: 'DetectedFace' object has no attribute 'bbox_xywh'`, interrumpiendo el culling.

## 2. Archivos Modificados
1. `backend/services/face_engine_adapter.py`:
   - Se agregaron en `DetectedFace` las propiedades `@property bbox_xywh` y `@property bbox_xyxy`.
   - Se aseguró extracción con fallback `getattr(f, "bbox_xywh", None) or getattr(f, "bbox", [0, 0, 0, 0])`.
2. `backend/services/scene_classifier.py`:
   - Se implementó extracción resiliente con fallback `getattr(face, "bbox_xywh", None) or getattr(face, "bbox", [0, 0, 0, 0])`.

## 3. Checklist de Implementación
- [x] Implementar `@property bbox_xywh` y `@property bbox_xyxy` en `DetectedFace`.
- [x] Aplicar lectura segura de coordenadas en `scene_classifier.py`.
- [x] Crear test unitario en `backend/tests/test_detected_face_compat.py`.
- [x] Ejecutar suite de pruebas de regresión (todos los tests pasando).
