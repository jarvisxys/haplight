"""Matching and counting logic of the UVH-26 kernel measurement (vision/uvh26_kernel.py)."""
import importlib.util
from pathlib import Path

import numpy as np
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("uvh26_kernel", ROOT / "vision" / "uvh26_kernel.py")
uk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(uk)

CATS = [{"id": i + 1, "name": n} for i, n in enumerate(
    ["Hatchback", "Sedan", "SUV", "MUV", "Bus", "Truck", "Three-wheeler", "Two-wheeler", "LCV",
     "Mini-bus", "Tempo-traveller", "Bicycle", "Van", "Others"])]


def test_classes_follow_size_order():
    cfg = yaml.safe_load((ROOT / "configs" / "default.yaml").read_text(encoding="utf-8"))
    assert uk.STUDY_CLASSES == cfg["sensing"]["size_order"]


def test_category_map_fixed_mapping():
    m = uk.category_map(CATS)
    idx = {n: uk.STUDY_CLASSES.index(c) for n, c in uk.UVH_TO_STUDY.items()}
    assert m[14] == -1  # Others excluded
    assert m[7] == idx["Three-wheeler"] == uk.STUDY_CLASSES.index("auto")
    assert m[11] == uk.STUDY_CLASSES.index("bus")  # Tempo-traveller
    assert m[9] == uk.STUDY_CLASSES.index("truck")  # LCV
    assert m[12] == uk.STUDY_CLASSES.index("twowheeler")  # Bicycle
    with pytest.raises(ValueError):
        uk.category_map(CATS + [{"id": 99, "name": "Tractor"}])


def test_iou_and_match():
    a = np.array([[0, 0, 10, 10]])
    assert uk.iou_xywh(a, a)[0, 0] == pytest.approx(1.0)
    assert uk.iou_xywh(a, [[5, 0, 10, 10]])[0, 0] == pytest.approx(50 / 150)
    gt = np.array([[0, 0, 10, 10], [20, 0, 10, 10]])
    pred = np.array([[21, 0, 10, 10], [1, 0, 10, 10], [100, 100, 5, 5]])
    assert sorted(uk.match(gt, pred, 0.5)) == [(0, 1), (1, 0)]
    assert uk.match(gt, np.zeros((0, 4)), 0.5) == []


def test_match_prefers_cardinality():
    # gt0 overlaps both predictions; gt1 only p0. Max-IoU-greedy would starve gt1.
    gt = np.array([[0, 0, 10, 10], [2, 0, 10, 10]])
    pred = np.array([[1, 0, 10, 10], [-2, 0, 10, 10]])
    assert len(uk.match(gt, pred, 0.5)) == 2


def test_image_records_counts_hits_misses_fp_and_excluded():
    car, bus = uk.STUDY_CLASSES.index("car"), uk.STUDY_CLASSES.index("bus")
    gt_cls = np.array([car, bus, -1, car])
    gt_box = np.array([[0, 0, 10, 10], [20, 0, 10, 10], [40, 0, 10, 10], [60, 0, 10, 10]])
    pred_cls = np.array([car, car, bus, bus, car])
    pred_sc = np.array([0.9, 0.8, 0.9, 0.2, 0.9])
    pred_box = np.array([[0, 0, 10, 10],     # hit car->car
                         [20, 0, 10, 10],    # bus detected as car
                         [40, 0, 10, 10],    # matched to an excluded box: neither hit nor FP
                         [60, 0, 10, 10],    # below the confidence threshold: car missed
                         [200, 0, 10, 10]])  # false positive
    recs, fp = uk.image_records(gt_cls, gt_box, pred_cls, pred_sc, pred_box, conf=0.5, iou_thr=0.5)
    assert sorted((c, k) for c, k, _ in recs) == sorted([(car, car), (bus, car), (car, -1)])
    assert fp == 1
    conf, miss, n = uk.counts_from_records(recs)
    K, q = uk.kernel(conf, miss, n)
    assert K[car, car] == 1.0 and K[bus, car] == 1.0
    assert q[car] == pytest.approx(0.5) and q[bus] == 0.0
    assert np.isnan(K[0]).all() and np.isnan(q[0])


def test_excluded_prediction_is_a_miss():
    car = uk.STUDY_CLASSES.index("car")
    recs, fp = uk.image_records(np.array([car]), np.array([[0, 0, 10, 10]]), np.array([-1]),
                                np.array([0.9]), np.array([[0, 0, 10, 10]]), conf=0.5, iou_thr=0.5)
    assert recs == [(car, -1, 100.0)] and fp == 0


def test_bootstrap_brackets_point_estimate():
    rng = np.random.default_rng(1)
    N = 200
    pc = np.zeros((N, uk.NC, uk.NC))
    pm = np.zeros((N, uk.NC))
    pn = np.zeros((N, uk.NC))
    for i in range(N):
        for c in range(uk.NC):
            m = rng.integers(5, 15)
            hit = rng.binomial(m, 0.8)
            right = rng.binomial(hit, 0.9)
            pc[i, c, c] = right
            pc[i, c, (c + 1) % uk.NC] = hit - right
            pm[i, c] = m - hit
            pn[i, c] = m
    K, q = uk.kernel(pc.sum(0), pm.sum(0), pn.sum(0))
    klo, khi, qlo, qhi = uk.bootstrap(pc, pm, pn, B=300, seed=0)
    assert np.all(klo <= K + 1e-12) and np.all(K <= khi + 1e-12)
    assert np.all(qlo <= q) and np.all(q <= qhi)
    assert np.all(khi - klo < 0.1)


def test_yolo_txt_loader(tmp_path):
    import json
    gt = {"images": [{"id": 1, "file_name": "a.png", "width": 100, "height": 50},
                     {"id": 2, "file_name": "b.png", "width": 100, "height": 50}],
          "annotations": [], "categories": CATS}
    (tmp_path / "gt.json").write_text(json.dumps(gt), encoding="utf-8")
    lab = tmp_path / "labels"
    lab.mkdir()
    # cls 6 = Three-wheeler (category_id 7); cls 13 = Others
    (lab / "a.txt").write_text("6 0.5 0.5 0.2 0.4 0.9\n13 0.1 0.1 0.1 0.1 0.8\n", encoding="utf-8")
    d = uk.dets_from_yolo_txt(lab, tmp_path / "gt.json", uk.category_map(CATS))
    cls, sc, xywh = d["a.png"]
    assert cls.tolist() == [uk.STUDY_CLASSES.index("auto"), -1]
    assert sc.tolist() == [0.9, 0.8]
    assert xywh[0].tolist() == pytest.approx([40, 15, 20, 20])
    assert len(d["b.png"][0]) == 0
