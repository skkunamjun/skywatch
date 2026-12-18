"""SkyWatch ML 도착 예측 (연구용 시험)

김포↔제주 도착편의 지연(분)을 '예정 도착 70분 전'에 알 수 있는 정보만으로 예측한다.
- 모델: 선형회귀 (연구 저장소 skywatch-eta-research, '주말' 변수 제외 — 발표 부록 K에서 가장 안정적)
- 학습: 2026.12.3~18 김포↔제주 도착 1,582편 (공동운항 제외, 180분 이상 지연 제외)
  — 연구 저장소에 쌓인 자동 수집 자료로 다시 학습 (환류 1회, 12/17 첫 탑재 모델은 12/3~15 1,296편)
- 변수: 예정 시간대, 같은 항공사 선행 도착편 지연, 항공사(30편 미만은 '기타'로 묶음), 방향
- 세 모델(선형회귀·랜덤포레스트·XGBoost)을 모두 계산하고, 그중 가장 이른 도착시각을 'ML 예측 도착'으로 쓴다.
- 검증(12/8~18 날짜별 이어 시험 714편, 평균 오차):
  예정시각 그대로 11.2분 · 선형회귀 12.1분 · 랜덤포레스트 14.0분 · XGBoost 15.0분 · 세 모델 중 가장 이른 시각 10.8분
  (가장 이른 시각 < 예정시각, 윌콕슨 단측 p=0.036) · 30분 이상 지연편 25편: 54.9분 → 49.3분
- 선형회귀는 아래 계수로, 랜덤포레스트·XGBoost는 ml_trees.npz(트리 배열)로 numpy만 써서 계산한다.
  ml_trees.npz가 없거나 읽지 못하면 선형회귀만 쓴다. 계수·배열은 연구 저장소의 export_models.py로 다시 만든다.
"""
import os
from datetime import datetime, timedelta

import numpy as np

MODEL_VERSION = "3M-2026.12.18"
INTERCEPT = -14.372
COEF_HOUR = 1.617          # 예정 도착 시각(0~23시) 1시간당
COEF_PREV = 0.451          # 선행 도착편 지연 1분당
COEF_AIRLINE = {           # 학습 30편 이상 항공사
    "대한항공": 2.222, "아시아나항공": -2.480, "에어서울": 0.212, "이스타항공": -1.115,
    "제주항공": -3.146, "진에어": 4.480, "트리니티항공": -0.089,
}
COEF_OTHER = -0.085        # 그 밖의 항공사(파라타·에어부산 등 30편 미만, 학습에 없던 항공사)
COEF_DIRECTION = {"CJU->GMP": -1.116, "GMP->CJU": 1.116}
LEAD_MIN = 70              # 예측 기준 시점: 예정 도착 70분 전
VALID_MAE = 10.8           # 세 모델 중 가장 이른 시각: 날짜별 이어 시험 평균 오차(분)
BASE_MAE = 11.2            # 같은 편들에서 예정시각 그대로 쓸 때 평균 오차(분)

MODEL_MAE = {"선형회귀": 12.1, "랜덤포레스트": 14.0, "XGBoost": 15.0}

ROUTES = {("GMP", "CJU"): "GMP->CJU", ("CJU", "GMP"): "CJU->GMP"}
_TREES = None


def _trees():
    """랜덤포레스트·XGBoost 트리 배열을 한 번만 읽는다. 실패하면 빈 dict."""
    global _TREES
    if _TREES is None:
        try:
            z = np.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ml_trees.npz"))
            _TREES = {k: z[k] for k in z.files}
        except Exception as e:  # 파일 없음 등 → 선형회귀만 사용
            print(f"[ml_eta] 트리 모델 읽기 실패, 선형회귀만 사용: {e}")
            _TREES = {}
    return _TREES


def _tree_sum(x, p, le):
    node = p["roots"].copy()
    while True:
        leaf = p["left"][node] < 0
        if leaf.all():
            return p["val"][node]
        v = x[p["feat"][node]]
        go = (v <= p["thr"][node]) if le else (v < p["thr"][node])
        node = np.where(leaf, node, np.where(go, p["left"][node], p["right"][node]))


def _features(hour, prev, airline, direction, cats):
    al = airline if airline in cats else "기타"
    x = [hour, prev] + [1.0 if al == c else 0.0 for c in cats] + [1.0 if direction == d else 0.0 for d in ("CJU->GMP", "GMP->CJU")]
    return np.array(x, dtype=np.float64)


def _t(s):
    try:
        return datetime.strptime(str(s).strip()[:12], "%Y%m%d%H%M")
    except (TypeError, ValueError):
        return None


def prev_delay(rec, schedule, now):
    """같은 항공사의 김포↔제주 도착편 중, 기준 시점(예정 도착 70분 전, 아직 안 됐으면 지금)까지
    실제로 도착한 편의 지연(분). 예정시각이 가장 늦은 편(같으면 나중에 도착한 편)을 쓰고, 없으면 0."""
    plan = _t(rec.get("arrPlan"))
    cut = min(now, plan - timedelta(minutes=LEAD_MIN))
    best = None
    for r in schedule.values():
        if r is rec or r.get("airline") != rec.get("airline"):
            continue
        if (r.get("depCode"), r.get("arrCode")) not in ROUTES:
            continue
        if (r.get("arrRmk") or "").strip() != "도착":
            continue
        p, e = _t(r.get("arrPlan")), _t(r.get("arrEst"))
        if not p or not e or p >= plan or e > cut:
            continue
        if best is None or (p, e) > best[:2]:   # 예정시각이 같으면 나중에 도착한 편
            best = (p, e, (e - p).total_seconds() / 60)
    return best[2] if best else 0.0


def predict(rec, schedule, now=None):
    """gw_schedule의 한 편(rec)에 대한 ML 예측. 김포↔제주 도착 전 편만, 아니면 None.
    세 모델의 예측(models)과, 그중 가장 이른 도착시각(eta·delay·pick)을 돌려준다.
    now는 KST naive datetime (gw_schedule의 시각과 같은 기준)."""
    if not rec:
        return None
    direction = ROUTES.get((rec.get("depCode"), rec.get("arrCode")))
    plan = _t(rec.get("arrPlan"))
    if not direction or not plan or (rec.get("arrRmk") or "").strip() == "도착":
        return None
    now = now or datetime.now()
    prev = prev_delay(rec, schedule, now)
    airline = rec.get("airline")
    delays = {"선형회귀": INTERCEPT + COEF_HOUR * plan.hour + COEF_PREV * prev
              + COEF_AIRLINE.get(airline, COEF_OTHER) + COEF_DIRECTION[direction]}
    t = _trees()
    if t:
        try:
            cats = [str(c) for c in t["cats"]]
            x = _features(plan.hour, prev, airline, direction, cats)
            rf = {k: t["rf_" + k] for k in ("left", "right", "feat", "thr", "val", "roots")}
            xg = {k: t["xg_" + k] for k in ("left", "right", "feat", "thr", "val", "roots")}
            delays["랜덤포레스트"] = float(_tree_sum(x, rf, True).mean())
            delays["XGBoost"] = float(t["xg_base"][0] + _tree_sum(x.astype(np.float32), xg, False).sum())
        except Exception as e:
            print(f"[ml_eta] 트리 모델 계산 실패, 선형회귀만 사용: {e}")
    models = [{"name": k, "delay": round(v), "mae": MODEL_MAE[k],
               "eta": (plan + timedelta(minutes=round(v))).strftime("%Y%m%d%H%M")} for k, v in delays.items()]
    pick = min(models, key=lambda m: m["delay"])          # 가장 이른 도착시각
    return {
        "eta": pick["eta"],
        "delay": pick["delay"],
        "pick": pick["name"],
        "models": models,
        "prev": round(prev),
        "basis": (plan - timedelta(minutes=LEAD_MIN)).strftime("%H:%M"),
        "mae": VALID_MAE if len(models) == 3 else MODEL_MAE["선형회귀"],
        "base_mae": BASE_MAE,
        "known_airline": airline in COEF_AIRLINE,
        "version": MODEL_VERSION,
    }
