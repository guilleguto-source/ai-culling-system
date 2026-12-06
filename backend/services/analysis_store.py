import logging
import sqlite3
import json
import hashlib
from pathlib import Path
from typing import Optional
import os
import numpy as np

from services.analysis import PhotoAnalysis

logger = logging.getLogger(__name__)

# v3: closed_eyes_count / face_count (conteo, no solo el booleano)
# v4: atributos de MediaPipe (caras válidas, mirada, sonrisa)
# v5: face_attrs — atributos POR cara (calibración y entrenamiento)
# v6: face_attrs se mide SIEMPRE (antes dependía de detect_closed_eyes: las
#     filas v5 creadas con la casilla apagada tienen face_attrs vacío y son
#     inservibles para la calibración).
from services.app_paths import get_analysis_dir as _get_analysis_dir

# v8: Motor Estético 7-ejes + Ponderación VIP de rostros.
# v9: Rescate Tonal IA (tonal_adjustments) altas luces y sombras.
# v10: Migración a UniFace (SCRFD + ArcFace nativo).
ANALYSIS_VERSION = 10

ANALYSIS_DIR = _get_analysis_dir()


from utils.json_utils import safe_dumps as _json_dumps


def _redirect_key(directory: str) -> str:
    return hashlib.sha1(str(Path(directory).resolve()).lower().encode("utf-8")).hexdigest()


def _get_db_path(directory: str) -> Path:
    # Hash the directory to create a unique db file
    dir_hash = hashlib.md5(directory.encode('utf-8')).hexdigest()
    target_dir = ANALYSIS_DIR if ANALYSIS_DIR is not None else _get_analysis_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    db_path = target_dir / f"{dir_hash}.db"
    if not db_path.exists():
        try:
            redirect_file = target_dir / f"{_redirect_key(directory)}.redirect"
            if redirect_file.exists():
                primary_dir = redirect_file.read_text(encoding="utf-8").strip()
                if primary_dir and primary_dir != directory:
                    primary_db = target_dir / f"{hashlib.md5(primary_dir.encode('utf-8')).hexdigest()}.db"
                    if primary_db.exists():
                        return primary_db
        except Exception:
            pass
    return db_path

def _schema_columns() -> list[str]:
    """Columnas que el código espera (se derivan del propio CREATE TABLE)."""
    return [
        "path", "mtime", "version", "index_val", "scene_type", "face_bboxes",
        "eye_landmarks", "face_sharpness", "any_closed_eyes", "closed_eyes_count",
        "face_count", "valid_face_count", "looking_away_count", "smiling_count",
        "face_attrs", "face_identities", "phash", "exif_datetime", "blur_score", "blur_flag",
        "sharp_anywhere", "aesthetic_score", "aesthetic_breakdown", "saliency_region", "pre_skin_lum",
        "pre_global_lum", "pre_clip_frac", "pre_wb", "tonal_adjustments", "error",
    ]


def _ensure_schema(conn: sqlite3.Connection) -> None:
    """
    Recrea la tabla si su esquema no coincide con el que espera el código.

    `CREATE TABLE IF NOT EXISTS` NO agrega columnas a una tabla que ya existe:
    al añadir campos nuevos, una base vieja seguía con el esquema antiguo y el
    INSERT fallaba ("no column named ..."). ANALYSIS_VERSION invalida las
    FILAS, no el ESQUEMA. Como esto es un caché, recrear es seguro: se
    regenera analizando.
    """
    existentes = [r[1] for r in conn.execute("PRAGMA table_info(photo_analysis)")]
    if not existentes:
        return                                  # tabla nueva: nada que migrar
    if set(existentes) != set(_schema_columns()):
        logger.info("Esquema de análisis desactualizado: se recrea el caché.")
        conn.execute("DROP TABLE photo_analysis")
        conn.commit()


def init_store(directory: str, extra_directories: Optional[list[str]] = None) -> sqlite3.Connection:
    target_dir = ANALYSIS_DIR if ANALYSIS_DIR is not None else _get_analysis_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    if extra_directories:
        norm_primary = str(Path(directory).resolve()).lower()
        for ext in extra_directories:
            try:
                if str(Path(ext).resolve()).lower() != norm_primary:
                    (target_dir / f"{_redirect_key(ext)}.redirect").write_text(directory, encoding="utf-8")
            except Exception as err:
                logger.debug(f"Error registrando redirect de análisis para {ext}: {err}")
    db_path = _get_db_path(directory)
    conn = sqlite3.connect(str(db_path), timeout=30.0, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL;")
    _ensure_schema(conn)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS photo_analysis (
            path TEXT PRIMARY KEY,
            mtime REAL,
            version INTEGER,
            index_val INTEGER,
            scene_type TEXT,
            face_bboxes TEXT,
            eye_landmarks TEXT,
            face_sharpness TEXT,
            any_closed_eyes BOOLEAN,
            closed_eyes_count INTEGER,
            face_count INTEGER,
            valid_face_count INTEGER,
            looking_away_count INTEGER,
            smiling_count INTEGER,
            face_attrs TEXT,
            face_identities TEXT,
            phash TEXT,
            exif_datetime TEXT,
            blur_score REAL,
            blur_flag BOOLEAN,
            sharp_anywhere REAL,
            aesthetic_score REAL,
            aesthetic_breakdown TEXT,
            saliency_region TEXT,
            pre_skin_lum REAL,
            pre_global_lum REAL,
            pre_clip_frac REAL,
            pre_wb TEXT,
            tonal_adjustments TEXT,
            error TEXT
        )
    """)
    conn.commit()
    return conn

def _row_to_analysis(data: dict) -> PhotoAnalysis:
    """Reconstruye un PhotoAnalysis desde una fila del caché (dict col→valor).
    Único lugar que conoce el mapeo columnas→objeto: load_analysis y
    get_all_analysis lo comparten para no divergir."""
    face_identities_raw = json.loads(data["face_identities"]) if data.get("face_identities") else []
    face_identities = [
        np.array(e, dtype=np.float32) if e is not None else None
        for e in face_identities_raw
    ] if face_identities_raw else []

    return PhotoAnalysis(
        index=data["index_val"],
        path=data["path"],
        mtime=data["mtime"],
        scene_type=data["scene_type"],
        face_bboxes=json.loads(data["face_bboxes"]) if data["face_bboxes"] else [],
        eye_landmarks=json.loads(data["eye_landmarks"]) if data["eye_landmarks"] else [],
        face_sharpness=json.loads(data["face_sharpness"]) if data["face_sharpness"] else [],
        any_closed_eyes=bool(data["any_closed_eyes"]),
        closed_eyes_count=data["closed_eyes_count"] or 0,
        face_count=data["face_count"] or 0,
        valid_face_count=data["valid_face_count"] or 0,
        looking_away_count=data["looking_away_count"] or 0,
        smiling_count=data["smiling_count"] or 0,
        face_attrs=json.loads(data["face_attrs"]) if data["face_attrs"] else [],
        face_identities=face_identities,
        phash=data["phash"] if data["phash"] else "",
        exif_datetime=data["exif_datetime"] if data["exif_datetime"] else "",
        blur_score=data["blur_score"],
        blur_flag=bool(data["blur_flag"]),
        sharp_anywhere=data["sharp_anywhere"],
        aesthetic_score=data["aesthetic_score"],
        aesthetic_breakdown=json.loads(data["aesthetic_breakdown"]) if data.get("aesthetic_breakdown") else {},
        saliency_region=json.loads(data["saliency_region"]) if data["saliency_region"] else None,
        pre_skin_lum=data["pre_skin_lum"],
        pre_global_lum=data["pre_global_lum"],
        pre_clip_frac=data["pre_clip_frac"],
        pre_wb=tuple(json.loads(data["pre_wb"])) if data["pre_wb"] else None,
        tonal_adjustments=json.loads(data["tonal_adjustments"]) if data.get("tonal_adjustments") else {},
        error=data["error"] if data["error"] else ""
    )


def load_analysis(conn: sqlite3.Connection, path: str, current_mtime: float) -> Optional[PhotoAnalysis]:
    cursor = conn.execute("SELECT * FROM photo_analysis WHERE path = ?", (path,))
    row = cursor.fetchone()
    if not row:
        return None

    col_names = [description[0] for description in cursor.description]
    data = dict(zip(col_names, row))

    if data["version"] != ANALYSIS_VERSION or data["mtime"] != current_mtime:
        return None

    # Guardia de CONTENIDO (además de la versión): una fila con caras pero sin
    # atributos medidos es inservible para calibración/descartes. Puede pasar
    # si un backend viejo en memoria escribió con lógica anterior — el número
    # de versión no protege contra procesos desactualizados.
    if (data["face_count"] or 0) > 0 and data["face_attrs"] in (None, "", "[]"):
        return None  # se re-analiza: caras sin atributos son inservibles para calibración

    return _row_to_analysis(data)

def refresh_mtimes(conn: sqlite3.Connection, paths: list[str]) -> int:
    """
    Re-sella el análisis con el mtime actual de cada foto.

    Necesario porque el propio pipeline escribe el XMP DENTRO del JPG al
    terminar: eso cambia el mtime y el análisis recién guardado quedaba
    invalidado por su propia escritura — el caché nunca acertaba y la
    re-selección "instantánea" volvía a analizarlo todo.

    Es seguro: el XMP solo toca metadatos; los píxeles no cambian, así que el
    análisis sigue siendo válido.
    """
    n = 0
    for p in set(paths):
        try:
            mtime = os.path.getmtime(p)
        except OSError:
            continue
        cur = conn.execute(
            "UPDATE photo_analysis SET mtime = ? WHERE path = ?", (mtime, p))
        n += cur.rowcount
    conn.commit()
    return n


def save_analysis(conn: sqlite3.Connection, analysis: PhotoAnalysis, mtime: float, commit: bool = True):
    face_identities_json = _json_dumps([
        e.tolist() if isinstance(e, np.ndarray) else e
        for e in analysis.face_identities
    ]) if getattr(analysis, "face_identities", None) else None

    conn.execute("""
        INSERT OR REPLACE INTO photo_analysis (
            path, mtime, version, index_val, scene_type, face_bboxes, eye_landmarks,
            face_sharpness, any_closed_eyes, closed_eyes_count, face_count,
            valid_face_count, looking_away_count, smiling_count, face_attrs, face_identities, phash, exif_datetime,
            blur_score, blur_flag, sharp_anywhere,
            aesthetic_score, aesthetic_breakdown, saliency_region, pre_skin_lum, pre_global_lum, pre_clip_frac, pre_wb, tonal_adjustments, error
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        analysis.path,
        mtime,
        ANALYSIS_VERSION,
        analysis.index,
        analysis.scene_type,
        _json_dumps(analysis.face_bboxes),
        _json_dumps(analysis.eye_landmarks),
        _json_dumps(analysis.face_sharpness),
        analysis.any_closed_eyes,
        analysis.closed_eyes_count,
        analysis.face_count,
        analysis.valid_face_count,
        analysis.looking_away_count,
        analysis.smiling_count,
        _json_dumps(analysis.face_attrs),
        face_identities_json,
        analysis.phash,
        analysis.exif_datetime,
        analysis.blur_score,
        analysis.blur_flag,
        analysis.sharp_anywhere,
        analysis.aesthetic_score,
        _json_dumps(getattr(analysis, "aesthetic_breakdown", {})),
        _json_dumps(analysis.saliency_region) if analysis.saliency_region else None,
        analysis.pre_skin_lum,
        analysis.pre_global_lum,
        analysis.pre_clip_frac,
        _json_dumps(analysis.pre_wb) if analysis.pre_wb else None,
        _json_dumps(analysis.tonal_adjustments) if analysis.tonal_adjustments else None,
        analysis.error
    ))
    if commit:
        conn.commit()

def get_all_analysis(directory: str) -> list[PhotoAnalysis]:
    """Todo el análisis cacheado de un directorio, SIN comprobar mtime ni
    versión (lo consumen la búsqueda semántica y el storyline, que trabajan
    sobre lo ya analizado). Cada objeto trae su `mtime` para poder resolver el
    embedding cacheado sin re-stat del disco."""
    db_path = _get_db_path(directory)
    if not db_path.exists():
        return []

    conn = sqlite3.connect(str(db_path))
    try:
        cursor = conn.execute("SELECT * FROM photo_analysis")
        col_names = [description[0] for description in cursor.description]
        results = []
        descartadas = 0
        for row in cursor.fetchall():
            data = dict(zip(col_names, row))
            try:
                results.append(_row_to_analysis(data))
            except Exception as e:
                descartadas += 1
                logger.warning("Fila de análisis corrupta (%s): %s",
                               data.get("path", "?"), e)
        if descartadas:
            logger.warning("get_all_analysis: %d filas corruptas descartadas de %s",
                           descartadas, directory)
        return results
    finally:
        conn.close()


def inspect_project_db(db_path: Path, include_count: bool = False) -> dict:
    """Inspecciona una DB de proyecto de forma segura cerrando siempre el descriptor."""
    from contextlib import closing
    sample_photo, directory, db_count = "", "", 0
    try:
        with closing(sqlite3.connect(str(db_path))) as conn:
            row = conn.execute("SELECT path FROM photo_analysis LIMIT 1").fetchone()
            if row and row[0]:
                sample_photo = row[0]
                directory = str(Path(row[0]).parent)
            if include_count:
                cnt = conn.execute("SELECT COUNT(*) FROM photo_analysis").fetchone()
                db_count = cnt[0] if cnt else 0
    except sqlite3.Error as exc:
        logger.debug("No se pudo inspeccionar DB %s: %s", db_path.name, exc)
    return {
        "db_path": db_path,
        "dir_hash": db_path.stem,
        "directory": directory,
        "sample_photo": sample_photo,
        "db_count": db_count,
    }


def project_cache_size_mb(db_path: Path, cache_root: Path) -> float:
    """Calcula el tamaño combinado (DB + carpeta de thumbnails) en MB."""
    total = db_path.stat().st_size if db_path.exists() else 0
    proj_dir = cache_root / db_path.stem
    if proj_dir.exists():
        for root, _, files in os.walk(proj_dir):
            for fname in files:
                try:
                    total += os.path.getsize(os.path.join(root, fname))
                except OSError:
                    pass
    return round(total / (1024 * 1024), 2)
