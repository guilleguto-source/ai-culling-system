"""
Test suite to verify:
1. Dynamic estimate for wedding photos in strict mode is ~20% (not 80%).
2. Wedding bursts guarantee 2 to 3 survivors per burst (for clusters with >= 2 photos).
3. Trim excess preserves at least 2 survivors per cluster in weddings.
4. Absolute eradication of 1-star ratings across all decisions and mappings.
"""
import pytest
from services.session_history_store import SessionHistoryStore
from services.settings_manager import load_settings
from services.decision import apply_decision_logic, trim_excess_to_target
from services.clustering import ImageCluster
from services.analysis import PhotoAnalysis
from services.ingester import ImageRecord


def test_wedding_strict_estimate_percentage():
    store = SessionHistoryStore()
    estimate = store.get_estimate(total_photos=3003, event_type="wedding", selectivity="few")
    # Must be ~20% (between 15% and 25%)
    assert estimate["estimated_percentage"] in (19, 20, 21), f"Unexpected pct: {estimate['estimated_percentage']}"
    assert 500 <= estimate["min_photos"] <= 750, f"Unexpected min/max: {estimate}"
    assert 500 <= estimate["max_photos"] <= 750, f"Unexpected min/max: {estimate}"


def test_wedding_burst_survivors_count_varying_sizes():
    # 1. Burst of 1 photo -> 1 survivor
    # 2. Burst of 2 photos -> 2 survivors
    # 3. Burst of 5 photos -> between 2 and 3 survivors
    records = [
        ImageRecord(path=f"img_{i}.jpg", filename=f"img_{i}.jpg", is_raw=False, linked_raw_path=None, phash="0", exif_datetime=None)
        for i in range(8)
    ]
    for r in records:
        r.error = False
        r.width = 4000
        r.height = 3000

    analyses = [
        PhotoAnalysis(
            index=i,
            path=f"img_{i}.jpg",
            blur_score=350.0 + i * 10,
            aesthetic_score=0.7,
            scene_type="group",
            valid_face_count=2,
            closed_eyes_count=0,
            looking_away_count=0,
            smiling_count=2,
            face_bboxes=[[100, 100, 200, 200]],
            face_attrs=[{"valid": True, "yaw": 0.0, "gaze_score": 0.9}],
            face_sharpness=[400.0],
            pre_global_lum=0.5,
        )
        for i in range(8)
    ]

    c_single = ImageCluster(cluster_id=0, scene_type="group", image_indices=[0], representative_index=0)
    c_pair = ImageCluster(cluster_id=1, scene_type="group", image_indices=[1, 2], representative_index=2)
    c_five = ImageCluster(cluster_id=2, scene_type="group", image_indices=[3, 4, 5, 6, 7], representative_index=7)

    rep_scores = {i: 0.55 + i * 0.04 for i in range(8)}
    trash_flags = [False] * 8
    prefs = {"event_type": "wedding", "selectivity_target": "standard", "detect_blurry": True, "detect_closed_eyes": True}
    settings = load_settings()

    results, demoted, final_selected, highlights = apply_decision_logic(
        records=records,
        analyses=analyses,
        clusters=[c_single, c_pair, c_five],
        rep_scores=rep_scores,
        all_scores=rep_scores,
        trash_flags=trash_flags,
        prefs=prefs,
        settings=settings,
        develop_by_idx={},
    )

    by_cluster = {}
    for r in results:
        by_cluster.setdefault(r["cluster_id"], []).append(r)

    # c_single (1 photo) -> 1 survivor
    sel_0 = [r for r in by_cluster[0] if r["label"] in ("selected", "highlighted")]
    assert len(sel_0) == 1

    # c_pair (2 photos) -> 2 survivors
    sel_1 = [r for r in by_cluster[1] if r["label"] in ("selected", "highlighted")]
    assert len(sel_1) == 2

    # c_five (5 photos) -> 2 or 3 survivors
    sel_2 = [r for r in by_cluster[2] if r["label"] in ("selected", "highlighted")]
    assert len(sel_2) in (2, 3)

    # All photos in results must have stars != 1
    for r in results:
        assert r["stars"] != 1, f"Found 1-star rating in: {r}"
        if r["label"] in ("selected", "highlighted"):
            assert r["stars"] in (2, 3)
        else:
            assert r["stars"] == 0


def test_wedding_trim_excess_preserves_at_least_two():
    records = [
        ImageRecord(path=f"img_{i}.jpg", filename=f"img_{i}.jpg", is_raw=False, linked_raw_path=None, phash="0", exif_datetime=None)
        for i in range(6)
    ]
    scores = {0: 0.4, 1: 0.5, 2: 0.8, 3: 0.7, 4: 0.9, 5: 0.85}

    cluster1 = ImageCluster(cluster_id=0, scene_type="portrait", image_indices=[0, 1, 2], representative_index=2)
    cluster2 = ImageCluster(cluster_id=1, scene_type="portrait", image_indices=[3, 4, 5], representative_index=4)

    initial_sel = {0, 1, 2, 3, 4, 5}

    # Demand an aggressive trim target (cuota = 1 photo) with wedding min_survivors_per_cluster = 2
    final_sel, demoted = trim_excess_to_target(
        final_selected_set=initial_sel,
        clusters=[cluster1, cluster2],
        scores=scores,
        records=records,
        target_frac=0.10, # Very low quota
        tolerance=0.0,
        min_survivors_per_cluster=2,
    )

    c1_survivors = [i for i in cluster1.image_indices if i in final_sel]
    c2_survivors = [i for i in cluster2.image_indices if i in final_sel]

    # Both clusters must preserve AT LEAST 2 photos
    assert len(c1_survivors) >= 2, f"Cluster 1 dropped below 2 survivors: {c1_survivors}"
    assert len(c2_survivors) >= 2, f"Cluster 2 dropped below 2 survivors: {c2_survivors}"


def test_no_one_star_ratings_in_settings():
    settings = load_settings()
    mapping = settings.get("ratings_mapping", {})
    for label, config in mapping.items():
        assert config.get("stars") != 1, f"Label {label} configured with 1 star: {config}"
