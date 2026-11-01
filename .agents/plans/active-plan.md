# Plan de Acción: Resolución Integral de Auditoría v3.0 Beta (36 Hallazgos)

## 1. Veredicto del Diagnóstico
**Acuerdo Total (100%):** La auditoría es rigurosa, verificable y no contiene falsos positivos. Se confirmaron en código todos los vectores críticos (S-1 a S-3, P-1), bugs funcionales (B-1 a B-3, 5.4, 5.5) y datos simulados en UI (Capítulo 8).

---

## 2. Plan por Fases Priorizadas

### Fase 0: Inmediato (Cerrar lo Explotable y Roto) [COMPLETADA]
- [x] **S-1 (Seguridad Backend):** Generar token de sesión en Electron (`crypto.randomUUID()`), inyectarlo en variable de entorno para FastAPI y pasarlo vía header en `apiClient`. Eliminar CORS comodín `*` en `backend/main.py`.
- [x] **S-2 (Path Traversal en Cache):** En `backend/routers/media.py:513`, validar `db_hash` con regex `^[a-fA-F0-9]{16,64}$` y verificar que `proj_cache_dir.resolve()` y `db_path.resolve()` estén estrictamente contenidos en sus directorios permitidos.
- [x] **S-3 (Bypass TLS y Monkey-patch):** Eliminar en `backend/services/siglip_service.py` las variables de entorno de bypass TLS y el monkey-patch a `httpx.Client`.
- [x] **B-1 (Crash UI por Logs):** En `src/renderer/src/App.tsx:130`, declarar estado de `logs` (`setLogs`) para evitar `ReferenceError`.
- [x] **B-2 (NameError en relight_faces):** En `backend/routers/advanced.py:166`, replicar cálculo booleano `has_faces` para evitar excepción 500 al procesar fotos sin `face_regions` previas.
- [x] **B-3 (Dimensiones Fijas 4000x3000):** En `backend/services/decision.py:403-459`, usar dimensiones reales `record.width` y `record.height` dinámicas para no desplazar máscaras en fotos verticales.
- [x] **S-4 (Ruta NAS en Binario):** En `src/main/backend.ts:239`, cambiar ruta por defecto del diálogo de carpetas a `app.getPath('pictures')`.
- [x] **P-2 (Licencia y Repo URL):** Añadir archivo `LICENSE` (MIT) en la raíz y corregir URL de clonado en `README.md`.
- [x] **Regresión / Tools:** Corregido bug latente en `backend/routers/tools.py:import_selection` donde el snapshot en memoria sobreescribía la promoción de selección.

---

### Fase 1: Privacidad del Repo y Confianza del Binario (Semana 1) [COMPLETADA]
- [x] **P-1 (Higiene y Desvinculación de Privacidad):**
  - Actualizado `.gitignore` para ignorar: `docs/audit_mattes/`, `.agents/audits/`, `.agents/research/`, `cull_lab/experiments/*.json`, `backend/scripts/*.json`, `*.local.json`, `*.vbs`.
  - Desvinculadas del índice Git todas las fotos de clientes reales, biometría y rutas UNC del NAS.
  - Creado `sessions.example.json` y migrado `backend/scripts/process_nas_sessions.py` a leer configuración desacoplada `sessions.local.json`.
  - Backup de seguridad de `.git` generado en `..\ai-culling-system-git-backup`.
- [x] **Modelo Verificado (S-3):** Anclados hashes SHA-256 verificados en catálogo `backend/services/model_downloader.py`.
- [x] **Puerto Dinámico en Electron (6.4):** Implementado `getAvailablePort(8000)` en `src/main/backend.ts` con propagación y sincronización de `BACKEND_URL` en `client.ts`.
- [x] **Typecheck en Build (5.2):** Creado `tsconfig.web.json`, instalados `@types/react` / `@types/react-dom`, añadido script `npm run typecheck` en `package.json` y resueltos todos los errores de tipado y hooks (5.5 en `DuelView.tsx`).

---

### Fase 2: Robustez, Calidad y Cero Ficción UI (Mes 1) [COMPLETADA]
- [x] **Fuga de RAM (6.1):** Liberar `thumb_ui` y `thumb_duel` de memoria inmediatamente tras persistir a disco en `backend/services/ingester.py`.
- [x] **Inmutabilidad de Resultados (6.2):** Retornar copia profunda en `job_manager.get_results()` y verificar que el directorio coincida en `/vip-subjects`.
- [x] **Eliminación de Datos Inventados (Capítulo 8):**
  - `PhotoDetail.tsx`: EXIF real o `—`, estrellas dinámicas según `foto.stars`, métricas reales o `null`, eliminado texto genérico prefabricado.
  - `LibraryView.tsx`: Conteo real de ráfagas basado en `Set(cluster_id)` o `—`, tiempo restante dinámico calculado en base a velocidad real de ingesta.
  - `SettingsModal.tsx`: Botones conectados a `checkSetupReady()` y `getHealth()` reales en lugar de `alert()` simulados.
  - `media.py`: Cero porcentajes inventados (*0.18, *0.35, *0.40) en proyectos sin snapshot; retorno explícito de `None`.
- [x] **Rules of Hooks (5.5):** Mover early return de `DuelView.tsx:15` después de `useMemo` y `useState`.
- [x] **Defectos puntuales (7.6):** `cluster_id` estable con MD5, `job_id` con UUID único, prevención de colisión de stems en `/export-previews` y migración a `model_dump()` en Pydantic v2.

---

### Fase 3: Integración del Motor Rust y CI (Trimestre) [COMPLETADA]
- [x] Conectar `phash_from_bytes_py` real en `rust_bridge.py` con fallback automático a PIL/imagehash y simplificado en `ingester.py`.
- [x] Corregir selector `det_model` en `face_engine_adapter.py` para instanciar `SCRFD(model_name=weight, confidence_threshold=...)` usando `SCRFD_500M_KPS` vs `SCRFD_10G_KPS` según configuración, resolviendo la cascada de 2 pasos.
- [ ] Workflow GitHub Actions (`pytest`, `tsc --noEmit`, `cargo check`) cuando se habilite CI remoto.
