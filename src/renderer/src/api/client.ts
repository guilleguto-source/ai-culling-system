/**
 * src/renderer/src/api/client.ts
 * Cliente API tipado y centralizado para la comunicación con el backend FastAPI.
 */

import {
  PresetItem,
  HardwareInfo,
  HardwareProfile,
  CullingEstimate,
  Settings,
  JobStatus,
  JobResults,
  BurstFaceCropsResponse,
  CalibrationCandidate,
  CalibrationStatsResponse,
  LearningSummary,
  CachedProject,
  LibraryProject,
  StorylineChapter,
  VIPSubject
} from '../types/api';

export let BACKEND_URL = 'http://127.0.0.1:8000';

if (typeof window !== 'undefined' && (window as any).api?.getBackendStatus) {
  (window as any).api.getBackendStatus().then((res: any) => {
    if (res?.url) BACKEND_URL = res.url;
  }).catch(() => {});
  if ((window as any).api?.onBackendStatusChange) {
    (window as any).api.onBackendStatusChange(() => {
      (window as any).api.getBackendStatus().then((res: any) => {
        if (res?.url) BACKEND_URL = res.url;
      }).catch(() => {});
    });
  }
}

let cachedApiToken: string = '';

async function getApiToken(): Promise<string> {
  if (cachedApiToken) return cachedApiToken;
  try {
    if (typeof window !== 'undefined' && (window as any).api?.getApiToken) {
      const token = await (window as any).api.getApiToken();
      if (token) {
        cachedApiToken = token;
        return cachedApiToken;
      }
    }
  } catch {
    // Fallback silencioso
  }
  return '';
}

if (typeof window !== 'undefined' && (window as any).api?.getApiToken) {
  (window as any).api.getApiToken().then((t: string) => {
    if (t) cachedApiToken = t;
  }).catch(() => {});
}

function appendTokenParam(url: string): string {
  if (!cachedApiToken) return url;
  const separator = url.includes('?') ? '&' : '?';
  return `${url}${separator}token=${encodeURIComponent(cachedApiToken)}`;
}

async function request<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const token = await getApiToken();
  const url = `${BACKEND_URL}${endpoint}`;
  const headers = {
    'Content-Type': 'application/json',
    ...(token ? { 'X-API-Token': token } : {}),
    ...(options?.headers || {})
  };

  const response = await fetch(url, {
    ...options,
    headers
  });

  if (!response.ok) {
    let errorDetail = response.statusText;
    try {
      const errorJson = await response.json();
      errorDetail = errorJson.detail || errorDetail;
    } catch {
      // Ignorar fallback a statusText
    }
    throw new Error(`API Error [${response.status}]: ${errorDetail}`);
  }

  return response.json();
}

export const apiClient = {
  // --- Sistema & Configuración ---
  getHealth: () => request<{ status: string; version: string; stale_code: boolean }>('/health'),

  getHardware: () => request<HardwareInfo>('/hardware'),

  getSettings: () => request<Settings>('/settings'),

  saveSettings: (settings: Settings) =>
    request<{ success: boolean; settings: Settings }>('/settings', {
      method: 'POST',
      body: JSON.stringify(settings)
    }),

  getProfiles: () => request<{ perfiles: string[] }>('/profiles'),

  saveProfile: (nombre: string) =>
    request<{ success: boolean; guardado: string }>('/profiles/save', {
      method: 'POST',
      body: JSON.stringify({ nombre })
    }),

  applyProfile: (nombre: string) =>
    request<{ success: boolean; aplicado: string }>('/profiles/apply', {
      method: 'POST',
      body: JSON.stringify({ nombre })
    }),

  deleteProfile: (nombre: string) =>
    request<{ success: boolean; eliminado: string }>('/profiles/delete', {
      method: 'POST',
      body: JSON.stringify({ nombre })
    }),



  // --- Culling & Pipeline ---
  getHardwareProfile: () => request<HardwareProfile>('/hardware-profile'),

  getCullingEstimate: (
    directory: string,
    eventType: string = 'wedding',
    selectivity: string = 'standard',
    extraDirectories?: string[]
  ) => {
    const extraParam =
      extraDirectories && extraDirectories.length > 0
        ? `&extra_dirs=${encodeURIComponent(JSON.stringify(extraDirectories))}`
        : '';
    return request<CullingEstimate>(
      `/estimate?directory=${encodeURIComponent(directory)}&event_type=${encodeURIComponent(eventType)}&selectivity=${encodeURIComponent(selectivity)}${extraParam}`
    );
  },

  getAvailablePresets: () => request<PresetItem[]>('/available-presets'),

  startIngest: (
    directory: string,
    mode: 'cull' | 'cull_edit' = 'cull_edit',
    eventType: string = 'wedding',
    selectivity: string = 'standard',
    preEditOverrides?: Record<string, any>,
    extraDirectories?: string[]
  ) =>
    request<{ job_id: string; status: string; mode: string }>('/ingest', {
      method: 'POST',
      body: JSON.stringify({
        directory,
        mode,
        event_type: eventType,
        selectivity,
        pre_edit_overrides: preEditOverrides,
        ...(extraDirectories && extraDirectories.length > 0 ? { extra_directories: extraDirectories } : {})
      })
    }),

  getStatus: () => request<JobStatus>('/status'),
  getResults: () => request<JobResults>('/results'),
  loadSession: (directory: string) => 
    request<{ status: string; results: any[]; stats: any }>('/session/load', {
      method: 'POST',
      body: JSON.stringify({ directory })
    }),

  // --- Herramientas de Cliente ---
  exportPreviews: (inputDir: string, outputDir: string, filterMode: string) =>
    request<{ status: string; exported: number; errors: number }>('/tools/export-previews', {
      method: 'POST',
      body: JSON.stringify({ input_dir: inputDir, output_dir: outputDir, filter_mode: filterMode })
    }),
    
  importSelection: (baseDir: string, filenames: string[], clientFolder?: string) =>
    request<{ status: string; updated: number }>('/tools/import-selection', {
      method: 'POST',
      body: JSON.stringify({ base_dir: baseDir, filenames, client_folder: clientFolder })
    }),

  // --- Metadatos, Copyright & GPS ---
  getMetadataConfig: () =>
    request<{
      profiles: Array<{
        id: string
        name: string
        creator: string
        copyright_notice: string
        credit?: string
        usage_terms?: string
        web_statement?: string
        is_default?: boolean
      }>
      taxonomy: Record<string, { label: string; has_age: boolean; default_age?: string; base_tags: string[] }>
      cities: string[]
    }>('/tools/metadata/config'),

  saveMetadataProfile: (profile: {
    id?: string
    name: string
    creator: string
    copyright_notice: string
    credit?: string
    usage_terms?: string
    web_statement?: string
    is_default?: boolean
  }) =>
    request<{ status: string; profile: any }>('/tools/metadata/profiles', {
      method: 'POST',
      body: JSON.stringify(profile)
    }),

  deleteMetadataProfile: (profileId: string) =>
    request<{ status: string }>(`/tools/metadata/profiles/${profileId}`, {
      method: 'DELETE'
    }),

  setDefaultMetadataProfile: (profileId: string) =>
    request<{ status: string }>(`/tools/metadata/profiles/${profileId}/set-default`, {
      method: 'POST'
    }),

  detectGPS: (directory: string) =>
    request<{
      has_gps: boolean
      latitude: number | null
      longitude: number | null
      suggested_city: string | null
      sample_file?: string
      existing_creator?: string | null
      existing_copyright?: string | null
    }>('/tools/metadata/detect-gps', {
      method: 'POST',
      body: JSON.stringify({ directory })
    }),

  applyBatchMetadata: (data: {
    directory: string
    filter_mode: 'all' | 'selected'
    profile_id?: string
    profile_custom?: any
    event_type: string
    age?: string
    protagonist?: string
    city?: string
    custom_tags?: string
    keywords_mode: 'append' | 'replace'
  }) =>
    request<{
      status: string
      updated_shots: number
      errors: number
      applied_metadata: any
    }>('/tools/metadata/apply-batch', {
      method: 'POST',
      body: JSON.stringify(data)
    }),

  // --- Ráfagas, Duelos & Rostros ---
  learnPreference: (winnerPath: string, loserPath: string) =>
    request<{ success: boolean; learned: boolean; xmp: Record<string, any> }>('/learn_preference', {
      method: 'POST',
      body: JSON.stringify({ winner_path: winnerPath, loser_path: loserPath })
    }),

  getBurstFaceCrops: (clusterId: number, directory?: string) => {
    const q = directory ? `?directory=${encodeURIComponent(directory)}` : '';
    return request<BurstFaceCropsResponse>(`/bursts/${clusterId}/face_crops${q}`);
  },

  // --- Calibración Facial ---
  getCalibrationCandidates: (directory: string, limit: number = 30) =>
    request<{
      atributos: Record<string, string[]>;
      etiquetadas: number;
      candidatas: CalibrationCandidate[];
    }>(`/calibration/candidates?directory=${encodeURIComponent(directory)}&limit=${limit}`),

  labelCalibration: (data: {
    photo_path: string;
    face_index: number;
    face_bbox: number[];
    labels: Record<string, string>;
    predictions?: Record<string, string>;
  }) =>
    request<{ success: boolean; guardadas: number; total: number }>('/calibration/label', {
      method: 'POST',
      body: JSON.stringify(data)
    }),

  getCalibrationStats: () => request<CalibrationStatsResponse>('/calibration/stats'),

  // --- Exportación, Pre-Edición & Lightroom ---
  applyEdits: (directory: string) =>
    request<{ success: boolean; edited: number; preset: string | null; xmp: Record<string, any> }>(
      '/apply_edits',
      {
        method: 'POST',
        body: JSON.stringify({ directory })
      }
    ),

  reimportXmp: (directory: string) =>
    request<{
      success: boolean;
      corrections: number;
      upgraded: number;
      downgraded: number;
      learned: number;
      total_examples: number;
      hint?: string;
    }>('/reimport_xmp', {
      method: 'POST',
      body: JSON.stringify({ directory })
    }),

  checkUndo: (directory: string) =>
    request<{ disponible: boolean }>(`/undo_export/available?directory=${encodeURIComponent(directory)}`),

  undoExport: (directory: string) =>
    request<{ success: boolean; restauradas: number; limpiadas?: number; fallidas?: number; detail?: string }>(
      '/undo_export',
      {
        method: 'POST',
        body: JSON.stringify({ directory })
      }
    ),

  getSyncPending: () => request<{ events: string[] }>('/sync/pending'),

  snoozeSync: (directory: string, hours: number = 8.0) =>
    request<{ success: boolean }>('/sync/snooze', {
      method: 'POST',
      body: JSON.stringify({ directory, hours })
    }),

  dismissSync: (directory: string) =>
    request<{ success: boolean }>('/sync/dismiss', {
      method: 'POST',
      body: JSON.stringify({ directory })
    }),

  getLearningSummary: () => request<LearningSummary>('/learning/summary'),

  // --- Media, Búsqueda & Caché ---
  semanticSearch: (q: string, directory: string, limit: number = 50) =>
    request<{ results: { path: string; filename: string; score: number; thumb: string }[] }>(
      `/search/semantic?q=${encodeURIComponent(q)}&directory=${encodeURIComponent(directory)}&limit=${limit}`
    ),

  getStoryline: (directory: string) =>
    request<{ storyline: StorylineChapter[] }>(
      `/storyline?directory=${encodeURIComponent(directory)}`
    ),

  getStorylineVocabulary: () => request<{ vocabulary: string[] }>('/storyline/vocabulary'),

  renameStorylineChapter: (directory: string, chapterId: string, newName: string) =>
    request<{ status: string; term_learned: string }>('/storyline/rename', {
      method: 'POST',
      body: JSON.stringify({ directory, chapter_id: chapterId, new_name: newName })
    }),

  overrideStorylineChapter: (directory: string, photoPath: string, chapterId: string) =>
    request<{ status: string }>('/storyline/override', {
      method: 'POST',
      body: JSON.stringify({ directory, photo_path: photoPath, chapter_id: chapterId })
    }),

  getVIPSubjects: (directory: string) =>
    request<{ subjects: VIPSubject[] }>(
      `/vip-subjects?directory=${encodeURIComponent(directory)}`
    ),

  renameVIPSubject: (directory: string, identityId: number, name: string) =>
    request<{ status: string; identity_id: number; name: string }>('/vip-subjects/rename', {
      method: 'POST',
      body: JSON.stringify({ directory, identity_id: identityId, name })
    }),

  getCachedProjects: () => request<CachedProject[]>('/cache/projects'),

  getLibraryProjects: () => request<{ projects: LibraryProject[] }>('/library/projects'),

  cleanupLibrary: () =>
    request<{ success: boolean; deleted_count: number }>('/library/cleanup', {
      method: 'DELETE'
    }),

  clearCache: (directory: string, db_hash?: string) =>
    request<{ success: boolean }>('/cache/clear', {
      method: 'POST',
      body: JSON.stringify({ directory, db_hash })
    }),

  openCacheFolder: () =>
    request<{ success: boolean }>('/cache/open', {
      method: 'POST'
    }),

  getPresets: () =>
    request<{ active: string; recent: string[]; exposure_bias: number; enabled: boolean }>('/presets'),

  usePreset: (path: string) =>
    request<{ success: boolean; active: string; recent: string[] }>('/presets/use', {
      method: 'POST',
      body: JSON.stringify({ path })
    }),

  getExif: (path: string) =>
    request<Record<string, any>>(`/exif?path=${encodeURIComponent(path)}`),

  getLightroomPendingChanges: (directory: string, catalog_path: string) =>
    request<{ pendientes: number; total: number }>('/lightroom/pending_changes', {
      method: 'POST',
      body: JSON.stringify({ directory, catalog_path })
    }),

  getThumbnailUrl: (path: string, size: 'ui' | 'duel' = 'ui') =>
    appendTokenParam(`${BACKEND_URL}/thumbnail?path=${encodeURIComponent(path)}&size=${size}`),

  getPreviewUrl: (path: string, conEdicion: boolean = true) =>
    appendTokenParam(`${BACKEND_URL}/preview?path=${encodeURIComponent(path)}&con_edicion=${conEdicion}`),

  getStorylineUrl: (medoidThumb: string) => {
    const url = medoidThumb.startsWith('http') ? medoidThumb : `${BACKEND_URL}${medoidThumb.startsWith('/') ? '' : '/'}${medoidThumb}`;
    return appendTokenParam(url);
  },

  getFaceCropUrl: (path: string, bbox: number[], size: number = 256) => {
    const [x, y, w, h] = bbox;
    return appendTokenParam(`${BACKEND_URL}/bursts/face_crop_img?path=${encodeURIComponent(path)}&x=${x}&y=${y}&w=${w}&h=${h}&size=${size}`);
  },

  getCalibrationFaceUrl: (path: string, x: number, y: number, w: number, h: number) =>
    appendTokenParam(`${BACKEND_URL}/calibration/face?path=${encodeURIComponent(path)}&x=${x}&y=${y}&w=${w}&h=${h}`),

  getDebugOverlayUrl: (path: string) =>
    appendTokenParam(`${BACKEND_URL}/debug/overlay?path=${encodeURIComponent(path)}`),

  // --- Revelado Avanzado & 3D-LUT (Fase 3) ---
  getLutStatus: () => request<import('../types/api').LutStatusResponse>('/advanced/lut_status'),

  getLuts: () => request<{ luts: import('../types/api').LutProfile[] }>('/advanced/luts'),

  applyLut: (params: { lut_id?: string; strength?: number; image_paths?: string[] }) =>
    request<{ status: string; applied_count: number }>('/advanced/apply_lut', {
      method: 'POST',
      body: JSON.stringify(params)
    }),

  relightFaces: (params: { intensity?: number; image_paths?: string[] }) =>
    request<{ status: string; applied_count: number }>('/advanced/relight_faces', {
      method: 'POST',
      body: JSON.stringify(params)
    }),

  skinRetouch: (params: { smoothness?: number; image_paths?: string[] }) =>
    request<{ status: string; applied_count: number }>('/advanced/skin_retouch', {
      method: 'POST',
      body: JSON.stringify(params)
    }),

  // --- Configuración Inicial & Descarga de Modelos ---
  checkSetupReady: () =>
    request<{ ready: boolean; missing: string[] }>('/setup/required_ready'),

  getSetupModels: () =>
    request<{ models: any[] }>('/setup/models'),

  startModelDownload: (modelIds: string[]) =>
    request<{ started: boolean; message: string }>('/setup/download', {
      method: 'POST',
      body: JSON.stringify({ model_ids: modelIds })
    }),

  getModelDownloadStreamUrl: () => appendTokenParam(`${BACKEND_URL}/setup/download/stream`)
};

