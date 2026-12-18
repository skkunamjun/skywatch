"""SkyWatch ML 도착 예측 (연구용 시험)

김포↔제주 도착편의 지연(분)을 '예정 도착 70분 전'에 알 수 있는 정보만으로 예측한다.
- 모델: 선형회귀 (연구 저장소 skywatch-eta-research, '주말' 변수 제외 — 발표 부록 K에서 가장 안정적)
- 학습: 2026.12.3~18 김포↔제주 도착 1,582편 (공동운항 제외, 180분 이상 지연 제외)
  — 연구 저장소에 쌓인 자동 수집 자료로 다시 학습 (환류 1회, 12/17 첫 탑재 모델은 12/3~15 1,296편)
- 변수: 예정 시간대, 같은 항공사 선행 도착편 지연, 항공사, 방향
- 검증(12/8~18 날짜별 이어 시험 714편): 평균 오차 12.1분 (예정시각 그대로 11.2분),
  30분 이상 지연편 25편에서는 54.9분 → 42.6분으로 줄어듦 → 평소엔 예정시각이 낫고, 앞 편이 늦을 때 도움
외부 라이브러리 없이 계수만 사용한다. 계수는 연구 저장소의 학습 스크립트로 다시 만든다.
"""
from datetime import datetime, timedelta

MODEL_VERSION = "LR-2026.12.18"
INTERCEPT = -15.566
COEF_HOUR = 1.628          # 예정 도착 시각(0~23시) 1시간당
COEF_PREV = 0.444          # 선행 도착편 지연 1분당
COEF_AIRLINE = {           # 학습에 없던 항공사는 0
    "대한항공": 3.271, "아시아나항공": -1.426, "에어부산": -13.559, "에어서울": 1.296,
    "이스타항공": -0.077, "제주항공": -2.104, "진에어": 5.581, "트리니티항공": 0.954,
    "파라타항공": 6.065,
}
COEF_DIRECTION = {"CJU->GMP": -1.100, "GMP->CJU": 1.100}
LEAD_MIN = 70              # 예측 기준 시점: 예정 도착 70분 전
VALID_MAE = 12.1           # 날짜별 이어 시험 평균 오차(분)
BASE_MAE = 11.2            # 같은 편들에서 예정시각 그대로 쓸 때 평균 오차(분)

ROUTES = {("GMP", "CJU"): "GMP->CJU", ("CJU", "GMP"): "CJU->GMP"}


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
    now는 KST naive datetime (gw_schedule의 시각과 같은 기준)."""
    if not rec:
        return None
    direction = ROUTES.get((rec.get("depCode"), rec.get("arrCode")))
    plan = _t(rec.get("arrPlan"))
    if not direction or not plan or (rec.get("arrRmk") or "").strip() == "도착":
        return None
    now = now or datetime.now()
    prev = prev_delay(rec, schedule, now)
    delay = (INTERCEPT + COEF_HOUR * plan.hour + COEF_PREV * prev
             + COEF_AIRLINE.get(rec.get("airline"), 0.0) + COEF_DIRECTION[direction])
    eta = plan + timedelta(minutes=round(delay))
    return {
        "eta": eta.strftime("%Y%m%d%H%M"),
        "delay": round(delay),
        "prev": round(prev),
        "basis": (plan - timedelta(minutes=LEAD_MIN)).strftime("%H:%M"),
        "mae": VALID_MAE,
        "known_airline": rec.get("airline") in COEF_AIRLINE,
        "version": MODEL_VERSION,
    }
