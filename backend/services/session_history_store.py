"""
session_history_store.py — Persistencia y aprendizaje de retención real por tipo de evento.
Almacena el conteo inicial de la IA vs las fotos finales que el fotógrafo conservó para alimentar el Estimador Dinámico.
"""
from contextlib import closing
import sqlite3
import logging
import os
from pathlib import Path
from typing import Dict, Any, Optional
from datetime import datetime
from services.app_paths import get_user_data_dir

logger = logging.getLogger(__name__)

THEORETICAL_RATES = {
    "few": 0.20,
    "standard": 0.35,
    "more": 0.50
}

SELECTIVITY_BOUNDS = {
    "few": (0.12, 0.28),
    "standard": (0.24, 0.44),
    "more": (0.38, 0.60),
}


class SessionHistoryStore:
    def __init__(self, db_path: Optional[Path] = None):
        self._is_custom_db = db_path is not None
        if db_path is None:
            db_path = get_user_data_dir() / "session_history.db"
        self.db_path = db_path
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with closing(self._get_conn()) as conn:
            with conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS session_history (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        session_path TEXT,
                        event_type TEXT NOT NULL,
                        selectivity TEXT NOT NULL,
                        total_photos INTEGER NOT NULL,
                        ai_selected_count INTEGER NOT NULL,
                        final_kept_count INTEGER NOT NULL,
                        created_at TEXT NOT NULL
                    )
                """)

    def record_session(
        self,
        session_path: str,
        event_type: str,
        selectivity: str,
        total_photos: int,
        ai_selected_count: int,
        final_kept_count: int,
    ):
        """Registra una sesión finalizada con su resultado real."""
        if os.environ.get("PYTEST_CURRENT_TEST") and not self._is_custom_db:
            return
        if total_photos < 50:
            return
        norm_path = (session_path or "").lower()
        if not norm_path or norm_path == "." or any(p in norm_path for p in ("pytest", "temp", "tmp", "\\appdata\\local\\temp")):
            return

        with closing(self._get_conn()) as conn:
            with conn:
                conn.execute("""
                    INSERT INTO session_history (
                        session_path, event_type, selectivity, total_photos,
                        ai_selected_count, final_kept_count, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    session_path, event_type, selectivity, total_photos,
                    ai_selected_count, final_kept_count, datetime.now().isoformat()
                ))
            logger.info(f"SessionHistoryStore: Sesión registrada para {event_type} ({final_kept_count}/{total_photos})")

    def get_estimate(self, total_photos: int, event_type: str, selectivity: str = "standard") -> Dict[str, Any]:
        """
        Calcula una estimación dinámica de fotos conservadas basándose en el historial real + modelo teórico.
        """
        theo_rate = THEORETICAL_RATES.get(selectivity, 0.35)
        bounds = SELECTIVITY_BOUNDS.get(selectivity, (0.24, 0.44))
        
        if total_photos <= 0:
            return {
                "total_photos": 0,
                "min_photos": 0,
                "max_photos": 0,
                "estimated_percentage": round(theo_rate * 100),
                "is_calibrated": False,
                "samples_count": 0
            }

        with closing(self._get_conn()) as conn:
            cur = conn.execute("""
                SELECT total_photos, final_kept_count, selectivity
                FROM session_history
                WHERE event_type = ? AND total_photos >= 50
                ORDER BY id DESC LIMIT 10
            """, (event_type,))
            rows = cur.fetchall()

        samples_count = len(rows)
        if samples_count == 0:
            # Sin historial: usar modelo puramente teórico
            effective_rate = theo_rate
            is_calibrated = False
        else:
            # Calcular el factor de sesgo personal del fotógrafo
            # comparando lo conservado real vs lo esperado teórico de cada sesión
            kept_sum = sum(r["final_kept_count"] for r in rows)
            expected_sum = sum(
                r["total_photos"] * THEORETICAL_RATES.get(r["selectivity"], 0.35)
                for r in rows
            )
            bias_factor = (kept_sum / max(expected_sum, 1.0))
            # Acotar el factor de sesgo a un rango razonable [0.7x, 1.4x]
            bias_factor = max(0.70, min(1.40, bias_factor))
            
            # Factor de mezcla alfa: más muestras = mayor peso a la historia real (hasta 50%)
            alpha = min(0.50, samples_count * 0.10)
            calibrated_rate = theo_rate * ((1.0 - alpha) * 1.0 + alpha * bias_factor)
            effective_rate = max(bounds[0], min(bounds[1], calibrated_rate))
            is_calibrated = True

        # Rango con margen +/- 3%
        min_rate = max(bounds[0], effective_rate - 0.03)
        max_rate = min(bounds[1], effective_rate + 0.03)

        min_photos = max(1, int(round(total_photos * min_rate)))
        max_photos = max(min_photos, int(round(total_photos * max_rate)))

        return {
            "total_photos": total_photos,
            "min_photos": min_photos,
            "max_photos": max_photos,
            "estimated_percentage": round(effective_rate * 100),
            "is_calibrated": is_calibrated,
            "samples_count": samples_count
        }
