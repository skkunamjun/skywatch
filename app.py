import streamlit as st
import requests
import time
import json
import os
import math
import html
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from flight_id import candidate_callsigns, normalize_flight_id
import ml_eta

KST = ZoneInfo("Asia/Seoul")

# Streamlit Cloud는 st.secrets, 로컬은 .env 파일 사용
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

def get_secret(key):
    try:
        return st.secrets[key]
    except Exception:
        return os.getenv(key)

DATA_GO_KR_KEY    = get_secret("DATA_GO_KR_KEY")
ANTHROPIC_API_KEY = get_secret("ANTHROPIC_API_KEY")
VWORLD_API_KEY    = get_secret("VWORLD_API_KEY")

st.set_page_config(
    page_title="SkyWatch",
    page_icon="✈️",
    layout="wide"
)

# ── 전체 스타일 ──
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
}
.stApp {
    background: linear-gradient(135deg, #0a0e1a 0%, #0d1b2a 50%, #0a0e1a 100%);
    color: #e0e6f0;
}
/* 지도: 화면 폭 전체 + 화면 높이 75% (지도 iframe은 st.components.v1.html 하나뿐) */
/* → 고정 760px로 변경: 75vh가 Streamlit이 잡은 자리(height 인자)보다 커지면 아래 카드와 겹침. height 인자와 같은 값 유지 */
.block-container { padding: 4rem 1rem 1rem 1rem !important; max-width: 100% !important; }
.block-container .sky-header { margin-bottom: 0.5rem; padding-top: 14px; padding-bottom: 14px; }
iframe[srcdoc] { height: 760px !important; }
/* 60초 자동 갱신(재실행) 중 Streamlit이 이전 화면을 흐리게(stale) 처리하는 효과 끔 */
[data-testid="stElementContainer"][data-stale="true"] { opacity: 1 !important; transition: none !important; }
/* 지도용 숨은 데이터 칸(#sw-live)이 자리(빈 공간)를 차지하지 않게 — DOM에는 남아 지도 JS가 읽음 */
[data-testid="stElementContainer"]:has(#sw-live) { display: none !important; }
.sky-header {
    background: linear-gradient(90deg, #0d1b2a, #1a3a5c);
    border-bottom: 1px solid #1e3a5f;
    padding: 20px 30px;
    margin: -1rem -1rem 2rem -1rem;
    display: flex;
    align-items: center;
    gap: 15px;
}
.sky-header h1 {
    font-size: 2rem;
    font-weight: 700;
    color: #ffffff;
    margin: 0;
    letter-spacing: 2px;
}
.sky-header span {
    font-size: 0.9rem;
    color: #7ab3d4;
    margin: 0;
}
.metric-card {
    background: linear-gradient(135deg, #0f2237, #1a3a5c);
    border: 1px solid #1e4976;
    border-radius: 12px;
    padding: 20px;
    text-align: center;
    box-shadow: 0 4px 20px rgba(0,100,200,0.15);
}
.metric-card .metric-value {
    font-size: 2.2rem;
    font-weight: 700;
    color: #4fc3f7;
    line-height: 1;
}
.metric-card .metric-label {
    font-size: 0.8rem;
    color: #7ab3d4;
    margin-top: 6px;
    text-transform: uppercase;
    letter-spacing: 1px;
}
.alert-banner {
    background: linear-gradient(90deg, #2d1b00, #3d2600);
    border: 1px solid #f39c12;
    border-left: 4px solid #f39c12;
    border-radius: 8px;
    padding: 12px 16px;
    margin: 6px 0;
    color: #f9ca74;
    font-size: 0.88rem;
}
.search-section {
    background: linear-gradient(135deg, #0f2237, #1a3a5c);
    border: 1px solid #1e4976;
    border-radius: 14px;
    padding: 24px;
    margin: 20px 0;
}
.search-title {
    font-size: 1.1rem;
    font-weight: 600;
    color: #4fc3f7;
    margin-bottom: 14px;
    letter-spacing: 1px;
}
.result-card {
    background: linear-gradient(135deg, #0a1929, #0f2a3d);
    border: 1px solid #1e4976;
    border-radius: 10px;
    padding: 16px;
    margin: 10px 0;
}
.result-card .result-title {
    font-size: 1rem;
    font-weight: 600;
    color: #81d4fa;
    margin-bottom: 10px;
}
.result-metric {
    display: inline-block;
    background: #0d2137;
    border: 1px solid #1e4976;
    border-radius: 8px;
    padding: 8px 14px;
    margin: 4px;
    text-align: center;
}
.result-metric .rm-val { font-size: 1.2rem; font-weight: 700; color: #4fc3f7; }
.result-metric .rm-label { font-size: 0.7rem; color: #7ab3d4; }
.section-title {
    font-size: 1.1rem;
    font-weight: 600;
    color: #4fc3f7;
    letter-spacing: 1px;
    padding: 8px 0;
    border-bottom: 1px solid #1e4976;
    margin-bottom: 16px;
}
div[data-testid="stMetric"] {
    background: linear-gradient(135deg, #0f2237, #1a3a5c);
    border: 1px solid #1e4976;
    border-radius: 12px;
    padding: 16px;
}
div[data-testid="stMetricValue"] { color: #4fc3f7 !important; }
div[data-testid="stMetricLabel"] { color: #7ab3d4 !important; }
input[type="text"] {
    background: #0a1929 !important;
    border: 1px solid #1e4976 !important;
    color: #e0e6f0 !important;
    border-radius: 8px !important;
}
.stButton button {
    background: linear-gradient(90deg, #1565c0, #1976d2) !important;
    color: white !important;
    border: none !important;
    border-radius: 8px !important;
    font-weight: 600 !important;
    letter-spacing: 0.5px !important;
}
.stButton button:hover {
    background: linear-gradient(90deg, #1976d2, #1e88e5) !important;
}
hr { border-color: #1e3a5f !important; }
.click-hint {
    background: rgba(79,195,247,0.08);
    border: 1px solid #1e4976;
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 0.8rem;
    color: #7ab3d4;
    text-align: center;
    margin-bottom: 10px;
}
.progress-card {
    background: linear-gradient(135deg, #0a1929, #0f2a3d);
    border: 1px solid #1e4976;
    border-radius: 12px;
    padding: 18px;
    margin: 10px 0;
}
.progress-bar-wrap {
    background: #0a1929;
    border-radius: 20px;
    height: 16px;
    margin: 10px 0 6px 0;
    overflow: visible;
    border: 1px solid #1e4976;
    position: relative;
}
.progress-bar-fill {
    height: 100%;
    border-radius: 20px;
    background: linear-gradient(90deg, #1565c0, #4fc3f7);
    position: relative;
    min-width: 18px;
}
.airport-badge {
    display: inline-block;
    background: #0d2137;
    border: 1px solid #1e4976;
    border-radius: 6px;
    padding: 4px 10px;
    font-size: 0.85rem;
    font-weight: 700;
    color: #4fc3f7;
}
.eta-big {
    font-size: 1.5rem;
    font-weight: 700;
    color: #4fc3f7;
    text-align: center;
}
.eta-label {
    font-size: 0.75rem;
    color: #7ab3d4;
    text-align: center;
}
.arrival-alert {
    background: linear-gradient(90deg, #0d2200, #1a3300);
    border: 2px solid #76c442;
    border-left: 5px solid #76c442;
    border-radius: 10px;
    padding: 14px 16px;
    margin: 8px 0;
    animation: pulse-green 2s infinite;
}
.arrival-alert-warn {
    background: linear-gradient(90deg, #2d1b00, #3d2600);
    border: 2px solid #ffa726;
    border-left: 5px solid #ffa726;
    border-radius: 10px;
    padding: 14px 16px;
    margin: 8px 0;
}
@keyframes pulse-green {
    0%, 100% { box-shadow: 0 0 0 0 rgba(118,196,66,0.4); }
    50% { box-shadow: 0 0 12px rgba(118,196,66,0.3); }
}
.forecast-row {
    display: flex;
    gap: 5px;
    margin-top: 10px;
    flex-wrap: wrap;
}
.forecast-cell {
    flex: 1;
    background: #0d2137;
    border: 1px solid #1e4976;
    border-radius: 8px;
    padding: 8px 4px;
    text-align: center;
    min-width: 50px;
}
.forecast-cell .fc-time { font-size: 0.68rem; color: #7ab3d4; }
.forecast-cell .fc-icon { font-size: 1.1rem; line-height: 1.4; }
.forecast-cell .fc-temp { font-size: 0.82rem; font-weight: 700; color: #4fc3f7; }
</style>
""", unsafe_allow_html=True)

# ── 상수 ──
KOREA_BOUNDS = {
    "lamin": 24.0, "lomin": 115.0,   # 중국 동부 해안선 포함
    "lamax": 45.0, "lomax": 145.0    # 일본 동부 + 만주 포함
}

WEATHER_STATIONS = [
    {"name": "서울",  "nx": 60, "ny": 127, "lat": 37.5665, "lon": 126.9780},
    {"name": "강릉",  "nx": 92, "ny": 131, "lat": 37.7519, "lon": 128.8761},
    {"name": "대전",  "nx": 67, "ny": 100, "lat": 36.3504, "lon": 127.3845},
    {"name": "대구",  "nx": 89, "ny": 90,  "lat": 35.8714, "lon": 128.6014},
    {"name": "부산",  "nx": 98, "ny": 76,  "lat": 35.1796, "lon": 129.0756},
    {"name": "광주",  "nx": 58, "ny": 74,  "lat": 35.1595, "lon": 126.8526},
    {"name": "제주",  "nx": 52, "ny": 38,  "lat": 33.4996, "lon": 126.5312},
    {"name": "전주",  "nx": 63, "ny": 89,  "lat": 35.8242, "lon": 127.1479},
    {"name": "울산",  "nx": 102,"ny": 84,  "lat": 35.5384, "lon": 129.3114},
]

# 주요 공항 데이터
AIRPORTS = [
    {"name": "인천국제공항",   "iata": "ICN", "lat": 37.4602, "lon": 126.4407, "nx": 55, "ny": 124, "keyword": "인천"},
    {"name": "김포국제공항",   "iata": "GMP", "lat": 37.5583, "lon": 126.7906, "nx": 57, "ny": 126, "keyword": "김포"},
    {"name": "제주국제공항",   "iata": "CJU", "lat": 33.5113, "lon": 126.4928, "nx": 52, "ny": 38,  "keyword": "제주"},
    {"name": "김해국제공항",   "iata": "PUS", "lat": 35.1795, "lon": 128.9381, "nx": 97, "ny": 74,  "keyword": "부산"},
    {"name": "대구국제공항",   "iata": "TAE", "lat": 35.8964, "lon": 128.6586, "nx": 89, "ny": 91,  "keyword": "대구"},
    {"name": "광주공항",       "iata": "KWJ", "lat": 35.1264, "lon": 126.8088, "nx": 58, "ny": 74,  "keyword": "광주"},
    {"name": "청주국제공항",   "iata": "CJJ", "lat": 36.7166, "lon": 127.4987, "nx": 69, "ny": 107, "keyword": "청주"},
    {"name": "양양국제공항",   "iata": "YNY", "lat": 38.0613, "lon": 128.6693, "nx": 93, "ny": 137, "keyword": "양양"},
    {"name": "무안국제공항",   "iata": "MWX", "lat": 34.9913, "lon": 126.3828, "nx": 55, "ny": 72,  "keyword": "무안"},
    {"name": "울산공항",       "iata": "USN", "lat": 35.5935, "lon": 129.3522, "nx": 102,"ny": 84,  "keyword": "울산"},
    {"name": "여수공항",       "iata": "RSU", "lat": 34.8423, "lon": 127.6167, "nx": 73, "ny": 66,  "keyword": "여수"},
    {"name": "포항경주공항",   "iata": "KPO", "lat": 35.9880, "lon": 129.4200, "nx": 103,"ny": 94,  "keyword": "포항"},
    {"name": "원주공항",       "iata": "WJU", "lat": 37.4380, "lon": 127.9596, "nx": 83, "ny": 121, "keyword": "원주"},
    {"name": "군산공항",       "iata": "KUV", "lat": 35.9038, "lon": 126.6159, "nx": 60, "ny": 90,  "keyword": "군산"},
    {"name": "사천공항",       "iata": "HIN", "lat": 35.0883, "lon": 128.0706, "nx": 80, "ny": 75,  "keyword": "사천"},
]

# 국가코드 → 한글 국가명
COUNTRY_KO = {
    "Republic of Korea": "대한민국",
    "South Korea": "대한민국",
    "Korea": "대한민국",
    "United States": "미국",
    "Japan": "일본",
    "China": "중국",
    "Taiwan": "대만",
    "Hong Kong": "홍콩",
    "Macao": "마카오",
    "Germany": "독일",
    "France": "프랑스",
    "United Kingdom": "영국",
    "Netherlands": "네덜란드",
    "Switzerland": "스위스",
    "Austria": "오스트리아",
    "Belgium": "벨기에",
    "Italy": "이탈리아",
    "Spain": "스페인",
    "Portugal": "포르투갈",
    "Sweden": "스웨덴",
    "Norway": "노르웨이",
    "Denmark": "덴마크",
    "Finland": "핀란드",
    "Poland": "폴란드",
    "Russia": "러시아",
    "Ukraine": "우크라이나",
    "Turkey": "튀르키예",
    "Canada": "캐나다",
    "Mexico": "멕시코",
    "Brazil": "브라질",
    "Argentina": "아르헨티나",
    "Australia": "호주",
    "New Zealand": "뉴질랜드",
    "Singapore": "싱가포르",
    "Malaysia": "말레이시아",
    "Thailand": "태국",
    "Vietnam": "베트남",
    "Philippines": "필리핀",
    "Indonesia": "인도네시아",
    "India": "인도",
    "Pakistan": "파키스탄",
    "Saudi Arabia": "사우디아라비아",
    "United Arab Emirates": "아랍에미리트",
    "Qatar": "카타르",
    "Kuwait": "쿠웨이트",
    "Iran": "이란",
    "Iraq": "이라크",
    "Israel": "이스라엘",
    "Egypt": "이집트",
    "South Africa": "남아프리카공화국",
    "Ethiopia": "에티오피아",
    "Kenya": "케냐",
    "Nigeria": "나이지리아",
    "Ghana": "가나",
    "Mongolia": "몽골",
    "Kazakhstan": "카자흐스탄",
    "Uzbekistan": "우즈베키스탄",
    "Myanmar": "미얀마",
    "Cambodia": "캄보디아",
    "Laos": "라오스",
    "Bangladesh": "방글라데시",
    "Nepal": "네팔",
    "Sri Lanka": "스리랑카",
    "Maldives": "몰디브",
    "Czech Republic": "체코",
    "Slovakia": "슬로바키아",
    "Hungary": "헝가리",
    "Romania": "루마니아",
    "Bulgaria": "불가리아",
    "Greece": "그리스",
    "Croatia": "크로아티아",
    "Serbia": "세르비아",
    "Luxembourg": "룩셈부르크",
    "Ireland": "아일랜드",
    "Iceland": "아이슬란드",
    "Panama": "파나마",
    "Cayman Islands": "케이맨 제도",
    "Bermuda": "버뮤다",
    "Unknown": "알 수 없음",
    "": "미확인",
}

def country_ko(name):
    if not name:
        return "미확인"
    for key, val in COUNTRY_KO.items():
        if key.lower() in name.lower():
            return val
    return name

def dist_km(lat1, lon1, lat2, lon2):
    """두 좌표 사이 거리(km) 계산 - Haversine"""
    if None in (lat1, lon1, lat2, lon2):
        return 9999
    R = 6371
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = math.sin(d_lat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lon/2)**2
    return R * 2 * math.asin(math.sqrt(a))

# ── API 함수 ──
@st.cache_data(ttl=60, show_spinner=False)  # adsb.lol: IP당 하루 500회 제한 → 60초 캐시로 분당 1회만 호출
def get_flights():
    """adsb.lol 단일 소스, 김포·제주 중간 지점 기준 반경 250NM (API 최대값)"""
    seen = {}   # icao24 → 데이터 (중복 제거용)

    # ── 1. adsb.lol (airplanes.live와 스키마 동일, 클라우드 IP 차단 없음) ──
    try:
        r = requests.get(
            "https://api.adsb.lol/v2/point/35.53/126.64/250",
            headers={"User-Agent": "SkyWatch/3.0 (Korea Air Traffic Monitor)"},
            timeout=15
        )
        print(f"[adsb.lol] status={r.status_code} deny={r.headers.get('x-deny-reason','')}")
        if r.status_code == 200:
            for ac in r.json().get("ac", []):
                lat = ac.get("lat")
                lon = ac.get("lon")
                if lat is None or lon is None:
                    continue
                alt_raw = ac.get("alt_baro", 0)
                on_ground = alt_raw == "ground"
                alt_m = 0 if on_ground else (float(alt_raw) * 0.3048 if alt_raw else 0)
                gs = ac.get("gs", 0)
                icao = ac.get("hex", "").lower()
                seen[icao] = [
                    icao,                              # 0: ICAO hex
                    ac.get("flight", "").strip(),      # 1: 편명
                    country_ko(ac.get("r", "")),       # 2: 국가명(한글)
                    None, None,                        # 3,4: 미사용
                    float(lon), float(lat),            # 5,6: 경도/위도
                    alt_m,                             # 7: 고도(m)
                    on_ground,                         # 8: 지상여부
                    float(gs) * 0.514444 if gs else 0, # 9: 속도(m/s)
                    ac.get("track", 0) or 0,           # 10: 방향
                    ac.get("desc", ""),                # 11: 기종
                    ac.get("r", ""),                   # 12: 등록국코드
                    ac.get("orig", "") or ac.get("from", ""),  # 13: 출발공항 IATA
                    ac.get("dest", "") or ac.get("to", ""),    # 14: 도착공항 IATA
                ]
    except Exception as e:
        print("adsb.lol 오류:", e)

    return list(seen.values())

def get_weather_data():
    now = time.localtime()
    base_date = time.strftime("%Y%m%d", now)
    hour = now.tm_hour - (1 if now.tm_min < 10 else 0)
    if hour < 0: hour = 23
    base_time = f"{hour:02d}00"
    results = []
    for station in WEATHER_STATIONS:
        params = {
            "serviceKey": DATA_GO_KR_KEY, "pageNo": 1, "numOfRows": 10,
            "dataType": "JSON", "base_date": base_date, "base_time": base_time,
            "nx": station["nx"], "ny": station["ny"]
        }
        try:
            r = requests.get("http://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getUltraSrtNcst",
                             params=params, timeout=5)
            items = r.json().get("response", {}).get("body", {}).get("items", {}).get("item", [])
            w = {"name": station["name"], "lat": station["lat"], "lon": station["lon"],
                 "temp": None, "rain": None, "wind_speed": None, "wind_dir": None, "humidity": None, "sky": None}
            for item in items:
                cat, val = item.get("category"), item.get("obsrValue")
                if cat == "T1H": w["temp"] = float(val)
                elif cat == "RN1": w["rain"] = float(val)
                elif cat == "WSD": w["wind_speed"] = float(val)
                elif cat == "VEC": w["wind_dir"] = float(val)
                elif cat == "REH": w["humidity"] = float(val)
                elif cat == "PTY": w["sky"] = int(float(val))
            results.append(w)
        except:
            results.append({"name": station["name"], "lat": station["lat"], "lon": station["lon"],
                            "temp": None, "rain": None, "wind_speed": None, "wind_dir": None, "humidity": None, "sky": None})
    return results

def get_radar_image_url():
    """기상청 레이더 합성영상 URL 반환 (최근 5분 단위)"""
    import datetime
    now = datetime.datetime.now()
    minute = (now.minute // 5) * 5
    base = now.replace(minute=minute, second=0, microsecond=0) - datetime.timedelta(minutes=10)
    tm = base.strftime("%Y%m%d%H%M")
    try:
        url = "http://apis.data.go.kr/1360000/RadarImgInfoService/getCmpImg"
        params = {
            "serviceKey": DATA_GO_KR_KEY,
            "numOfRows": 1, "pageNo": 1,
            "dataType": "JSON",
            "prodType": "CMP_WRC",
            "startDateTime": tm,
            "endDateTime": tm,
        }
        r = requests.get(url, params=params, timeout=8)
        if r.status_code == 200:
            data = r.json()
            items = data.get("response", {}).get("body", {}).get("items", {}).get("item", [])
            if items:
                item = items[0] if isinstance(items, list) else items
                img_url = item.get("fileUrl") or item.get("imgUrl") or ""
                if img_url:
                    return img_url
    except Exception as e:
        pass
    return ""

def get_airport_weather(nx, ny):
    now = time.localtime()
    base_date = time.strftime("%Y%m%d", now)
    hour = now.tm_hour - (1 if now.tm_min < 10 else 0)
    if hour < 0: hour = 23
    base_time = f"{hour:02d}00"
    params = {
        "serviceKey": DATA_GO_KR_KEY, "pageNo": 1, "numOfRows": 10,
        "dataType": "JSON", "base_date": base_date, "base_time": base_time,
        "nx": nx, "ny": ny
    }
    try:
        r = requests.get("http://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getUltraSrtNcst",
                         params=params, timeout=5)
        items = r.json().get("response", {}).get("body", {}).get("items", {}).get("item", [])
        w = {"temp": None, "rain": None, "wind_speed": None, "wind_dir": None, "humidity": None, "sky": None}
        for item in items:
            cat, val = item.get("category"), item.get("obsrValue")
            if cat == "T1H": w["temp"] = float(val)
            elif cat == "RN1": w["rain"] = float(val)
            elif cat == "WSD": w["wind_speed"] = float(val)
            elif cat == "VEC": w["wind_dir"] = float(val)
            elif cat == "REH": w["humidity"] = float(val)
            elif cat == "PTY": w["sky"] = int(float(val))
        return w
    except:
        return {"temp": None, "rain": None, "wind_speed": None, "wind_dir": None, "humidity": None, "sky": None}

def get_weather_alerts():
    params = {"serviceKey": DATA_GO_KR_KEY, "pageNo": 1, "numOfRows": 20, "dataType": "JSON", "stnId": "108"}
    try:
        r = requests.get("http://apis.data.go.kr/1360000/WthrWrnInfoService/getWthrWrnMsg", params=params, timeout=5)
        items = r.json().get("response", {}).get("body", {}).get("items", {})
        if items:
            item_list = items.get("item", [])
            return [item_list] if isinstance(item_list, dict) else item_list
        return []
    except:
        return []

# ── TAGO 국내항공운항정보 API ──
# 문서 기준 정확한 공항ID (NAARK + ICAO코드)
TAGO_AIRPORT_ID = {
    "GMP": "NAARKSS", "ICN": "NAARKSI", "CJU": "NAARKPC",
    "PUS": "NAARKPK", "TAE": "NAARKTG", "CJJ": "NAARKJJ",
    "RSU": "NAARKNY", "YNY": "NAARKYY", "USN": "NAARKUL",
    "WJU": "NAARKWR", "KPO": "NAARKPO", "HIN": "NAARKJH",
    "MWX": "NAARKMU", "KUV": "NAARKKU",
}
TAGO_URL = "http://apis.data.go.kr/1613000/DmstcFlightNvgInfo/GetFlightOpratInfoList"

@st.cache_data(ttl=300)
def _load_tago_flights_cache():
    """TAGO 국내항공운항정보 - 주요 노선 조회 후 vihicleId 딕셔너리로 캐시
    
    API 명세 (문서 p.4):
      필수: depAirportId, arrAirportId, depPlandTime(YYYYMMDD)
      응답: vihicleId(편명), depAirportNm, arrAirportNm,
            depPlandTime(YYYYMMDDHHmm), arrPlandTime, airlineNm
    """
    today = time.strftime("%Y%m%d")
    result = {}

    # 주요 국내선 노선 (양방향, 수요 순)
    routes = [
        ("NAARKSS","NAARKPC"), ("NAARKPC","NAARKSS"),  # GMP↔CJU 최다
        ("NAARKSI","NAARKPC"), ("NAARKPC","NAARKSI"),  # ICN↔CJU
        ("NAARKSS","NAARKPK"), ("NAARKPK","NAARKSS"),  # GMP↔PUS
        ("NAARKSI","NAARKPK"), ("NAARKPK","NAARKSI"),  # ICN↔PUS
        ("NAARKSS","NAARKTG"), ("NAARKTG","NAARKSS"),  # GMP↔TAE
        ("NAARKSS","NAARKJJ"), ("NAARKJJ","NAARKSS"),  # GMP↔CJJ(청주)
        ("NAARKSS","NAARKNY"), ("NAARKNY","NAARKSS"),  # GMP↔RSU(여수)
        ("NAARKSS","NAARKUL"), ("NAARKUL","NAARKSS"),  # GMP↔USN(울산)
        ("NAARKPC","NAARKPK"), ("NAARKPK","NAARKPC"),  # CJU↔PUS
        ("NAARKSI","NAARKTG"), ("NAARKTG","NAARKSI"),  # ICN↔TAE
    ]

    for dep_id, arr_id in routes:
        try:
            r = requests.get(TAGO_URL, params={
                "serviceKey":  DATA_GO_KR_KEY,
                "numOfRows":   100,
                "pageNo":      1,
                "_type":       "json",
                "depAirportId": dep_id,
                "arrAirportId": arr_id,
                "depPlandTime": today,   # 문서 기준: 출발일 YYYYMMDD
            }, timeout=10)

            text = r.text.strip()
            if not text:
                continue

            # 공공데이터포털 에러 XML 처리 (에러코드 32=IP미등록 등)
            if text.startswith("<OpenAPI"):
                import xml.etree.ElementTree as ET
                try:
                    root = ET.fromstring(text)
                    code = root.findtext(".//returnReasonCode", "")
                    msg  = root.findtext(".//returnAuthMsg", "")
                    if code == "32":
                        pass  # IP 미등록 - 로컬에서는 정상
                    elif code:
                        print(f"[TAGO] {dep_id}→{arr_id}: 에러{code}({msg})")
                except:
                    pass
                continue

            data  = r.json()
            body  = data.get("response", {}).get("body", {})
            total = int(body.get("totalCount", 0) or 0)
            if total == 0:
                continue

            items = body.get("items", {}).get("item", [])
            if isinstance(items, dict):
                items = [items]

            for it in (items or []):
                # 문서 기준 응답 필드: vihicleId (편명). ICAO 콜사인도 매칭되도록 정규화.
                vid = normalize_flight_id(it.get("vihicleId") or "")
                if vid and vid not in result:
                    result[vid] = it

        except Exception:
            continue

    if result:
        first = next(iter(result.values()))
        print(f"[TAGO] 총 {len(result)}편 로딩 완료")
        print(f"[TAGO] 응답 필드: {list(first.keys())}")
    else:
        print("[TAGO] 0편 - 로컬 실행 시 정상 작동 예정")
    return result

def search_flight_info(callsign):
    """편명(vihicleId)으로 TAGO 캐시 검색"""
    cache = _load_tago_flights_cache()
    item  = cache.get(normalize_flight_id(callsign))
    return [item] if item else []


GW_ARRIVAL_URL = "https://apis.data.go.kr/B551178/flight-status/arrival"

def get_airport_delays(airport_keyword):
    """특정 공항의 지연·결항 편 조회
    ※ 한국공항공사_실시간 항공기 운항정보 조회_GW API 사용 (B551177은 폐기됨)
    """
    results = []
    airport_code = None
    for ap in AIRPORTS:
        if airport_keyword and (airport_keyword == ap["keyword"] or airport_keyword in ap["name"]):
            airport_code = ap["iata"]
            break
    if not airport_code:
        return results

    today = time.strftime("%Y%m%d")
    all_items = []
    page_no = 1
    while page_no <= 5:
        params = {
            "serviceKey": DATA_GO_KR_KEY, "pageNo": page_no, "numOfRows": 100,
            "searchday": today, "airport_code": airport_code, "line": "D", "type": "json",
        }
        try:
            r = requests.get(GW_ARRIVAL_URL, params=params, timeout=8)
            if r.status_code != 200:
                print(f"[GW API] 호출 실패: status={r.status_code}")
                break
            text = r.text.strip()
            if not text:
                break
            if text.startswith("<"):
                print(f"[GW API] XML 에러 응답: {text[:150]}")
                break
            data = r.json()
            if "OpenAPI_ServiceResponse" in data:
                header = data["OpenAPI_ServiceResponse"].get("cmmMsgHeader", {})
                print(f"[GW API] 오류(code={header.get('returnReasonCode')}): "
                      f"{header.get('returnAuthMsg') or header.get('errMsg')}")
                break
            body = data.get("response", {}).get("body", {})
            total_count = body.get("totalCount")
            item_list = body.get("items", {})
            if isinstance(item_list, dict):
                item_list = item_list.get("item", [])
            if isinstance(item_list, dict):
                item_list = [item_list]
            if not item_list:
                break
            all_items.extend(item_list)
            if not total_count or len(all_items) >= total_count:
                break
            page_no += 1
        except Exception as e:
            print(f"[GW API] 호출 예외: {e}")
            break

    for item in all_items:
        remark = item.get("rmkKor", "") or ""
        if any(kw in str(remark) for kw in ["지연", "결항", "Delay", "Cancel", "취소"]):
            results.append({
                "direction": "도착",
                "flight_id": item.get("flightid", ""),
                "airline": item.get("airline", ""),
                "airport": item.get("arrAirport", ""),
                "sched": item.get("scheduledatetime", ""),
                "remark": remark,
            })
    return results

def get_delayed_flights():
    """전체 지연·결항 조회"""
    return get_airport_delays("")

GW_STATUS_URL = "https://apis.data.go.kr/B551178/flight-status/"  # + "depart" / "arrival"

def _fetch_gw_status(kind, airport_code, searchday):
    """GW flight-status 한 공항의 국내선 출발(depart)/도착(arrival) 전체 (collect_eta.py 방식, 최대 5페이지)"""
    items = []
    for page_no in range(1, 6):
        r = requests.get(GW_STATUS_URL + kind, params={
            "serviceKey": DATA_GO_KR_KEY, "pageNo": page_no, "numOfRows": 100,  # 100 초과 시 서버 오류
            "searchday": searchday, "airport_code": airport_code, "line": "D", "type": "json",
        }, timeout=10)
        body = r.json().get("response", {}).get("body", {})
        page_items = body.get("items", {})
        if isinstance(page_items, dict):
            page_items = page_items.get("item", [])
        if isinstance(page_items, dict):
            page_items = [page_items]
        if not page_items:
            break
        items.extend(page_items)
        if len(items) >= (body.get("totalCount") or 0):
            break
    return items

@st.cache_data(ttl=300, show_spinner=False)
def get_gw_schedule():
    """김포·제주 출발/도착편 → {정규화 편명: 운항정보}. 같은 편명이 여러 건이면 현재 시각에 가장 가까운 편
    → 김해·대구·청주·광주 추가(국내선). 소규모 공항 편은 대부분 김포·제주 경유라 이미 포함, API 일일 한도 때문에 6곳만"""
    now = datetime.now(KST)
    searchday = now.strftime("%Y%m%d")
    by_route = {}
    for kind in ("depart", "arrival"):
        for ap in ("GMP", "CJU", "PUS", "TAE", "CJJ", "KWJ"):
            try:
                items = _fetch_gw_status(kind, ap, searchday)
            except Exception as e:
                print(f"[GW status] {kind} {ap} 실패: {e}")
                continue
            for it in items:
                if it.get("codeshare") == "Y":
                    continue
                fid = normalize_flight_id(it.get("flightid") or "")
                dep = it.get("depAirportCode") or ""
                arr = it.get("arrAirportCode") or it.get("arrvAirportCode") or ""  # depart 응답은 arrvAirportCode
                rec = by_route.setdefault((fid, dep, arr), {
                    "flightNo": fid, "airline": it.get("airline") or "",
                    "depCode": dep, "depName": it.get("depAirport") or "",
                    "arrCode": arr, "arrName": it.get("arrAirport") or "",
                })
                side = "dep" if kind == "depart" else "arr"
                rec[side + "Plan"] = it.get("scheduledatetime") or ""
                rec[side + "Est"]  = it.get("estimateddatetime") or ""
                rec[side + "Rmk"]  = it.get("rmkKor") or ""

    def gap_sec(rec):
        t = rec.get("depPlan") or rec.get("arrPlan") or ""
        try:
            return abs((datetime.strptime(t, "%Y%m%d%H%M") - now.replace(tzinfo=None)).total_seconds())
        except ValueError:
            return float("inf")

    schedule = {}
    for rec in by_route.values():
        if rec["flightNo"] not in schedule or gap_sec(rec) < gap_sec(schedule[rec["flightNo"]]):
            schedule[rec["flightNo"]] = rec
    print(f"[GW status] 국내 6개 공항 운항편 {len(schedule)}편 로딩")
    return schedule

@st.cache_data(ttl=300)
def get_fids_flights(airport_keyword, max_rows=15):
    """공항 전체 출도착 현황 조회 (FIDS 전광판용)
    한국공항공사_실시간 항공운항 현황 정보 상세 조회 서비스 (odcloud)
      GET https://api.odcloud.kr/api/FlightStatusListDTL/v1/getFlightStatusListDetail
      응답: {data:[{AIR_FLN, AIRLINE_KOREAN, IO, STD, ETD, RMK_KOR,
                    AIRPORT, CITY, GATE, BOARDING_KOR, ...}]}
    """
    results = []
    url = "https://api.odcloud.kr/api/FlightStatusListDTL/v1/getFlightStatusListDetail"
    try:
        r = requests.get(url, params={
            "serviceKey": DATA_GO_KR_KEY,
            "page": 1,
            "perPage": 200,
            "returnType": "JSON",
        }, timeout=10)

        text = (r.text or "").strip()
        if not text:
            print("[FIDS] 빈 응답")
            return []

        # odcloud 인증 실패는 JSON 에러 객체로 옴 (예: {"code":"...","msg":"..."})
        try:
            data = r.json()
        except Exception:
            print(f"[FIDS] 비정상 응답: {text[:150]}")
            return []

        if r.status_code != 200 or "data" not in data:
            print(f"[FIDS] 에러 status={r.status_code} body={str(data)[:150]}")
            return []

        rows = data.get("data", []) or []
        print(f"[FIDS] {len(rows)}건 수신")

        for it in rows:
            airport = it.get("AIRPORT", "") or ""
            if airport_keyword and airport_keyword not in airport:
                continue

            # IO: 출발/도착 구분 (O/D 또는 출발/도착 또는 I/O 모두 방어적 처리)
            io = str(it.get("IO", "")).strip().upper()
            if io in ("O", "D", "출발", "DEP"):
                direction = "출발"
            elif io in ("I", "A", "도착", "ARR"):
                direction = "도착"
            else:
                direction = "출발" if "출발" in io else "도착"

            remark = it.get("RMK_KOR", "") or ""
            std = str(it.get("STD", "") or "")
            etd = str(it.get("ETD", "") or "")
            sched_src = etd or std  # 변경시각 우선, 없으면 예정시각
            sched_fmt = (
                f"{sched_src[8:10]}:{sched_src[10:12]}"
                if len(sched_src) >= 12 else
                (f"{sched_src[:2]}:{sched_src[2:4]}" if len(sched_src) == 4 else sched_src)
            )

            is_cancel = any(kw in str(remark) for kw in ["결항", "취소", "Cancel"])
            is_delay  = any(kw in str(remark) for kw in ["지연", "Delay"])
            if remark and not any(kw in remark for kw in ["정상", "운항", "출발", "도착", "On Time"]):
                status = "🚫 결항" if is_cancel else ("🕐 지연" if is_delay else "✅ 정상")
            else:
                status = "✅ 정상"

            results.append({
                "direction": direction,
                "flight_id": it.get("AIR_FLN", "—") or "—",
                "airline":   it.get("AIRLINE_KOREAN", "") or it.get("AIRLINE_ENGLISH", ""),
                "airport":   airport,
                "sched":     sched_fmt,
                "remark":    remark or "정상 운항",
                "status":    status,
                "is_cancel": is_cancel,
                "is_delay":  is_delay,
            })
    except Exception as e:
        print(f"[FIDS] 호출 오류: {e}")
        return []

    results.sort(key=lambda x: x["sched"])
    return results[:max_rows]

def calc_flight_progress(cur_lat, cur_lon, dep_airport, arr_airport, speed_kmh):
    """현재 위치 기준 비행 진행률(%), 남은 거리, ETA 계산"""
    if not dep_airport or not arr_airport:
        return None
    total = dist_km(dep_airport["lat"], dep_airport["lon"],
                    arr_airport["lat"], arr_airport["lon"])
    remain = dist_km(cur_lat, cur_lon, arr_airport["lat"], arr_airport["lon"])
    if total <= 0:
        return None
    progress = max(0.0, min(100.0, (1 - remain / total) * 100))
    eta_min = int(remain / speed_kmh * 60) if speed_kmh > 50 else None
    eta_time = None
    if eta_min is not None:
        eta_ts = time.localtime(time.time() + eta_min * 60)
        eta_time = time.strftime("%H:%M", eta_ts)
    return {
        "progress": round(progress, 1),
        "total_km": round(total),
        "remain_km": round(remain),
        "eta_min": eta_min,
        "eta_time": eta_time,
    }

def analyze_flight_weather_ai(flight_info: dict, weather_info: dict, delay_info: list) -> str:
    """
    Claude API를 이용한 기상·운항 통합 AI 분석 코멘트 생성
    flight_info  : 편명, 출발지, 목적지, 고도, 속도, ETA 등
    weather_info : 목적지 공항 현재 날씨 (기온, 풍속, 강수, 하늘상태)
    delay_info   : 목적지 공항 지연·결항 편 리스트
    """
    if not ANTHROPIC_API_KEY:
        return "⚠️ AI 분석을 사용하려면 .env 파일에 ANTHROPIC_API_KEY를 설정해주세요."

    # 프롬프트 구성
    delay_text = ""
    if delay_info:
        delay_text = "\n".join(
            f"  - {d.get('flight','?')} ({d.get('airline','?')}) : {d.get('remark','지연')}"
            for d in delay_info[:5]
        )
    else:
        delay_text = "  현재 지연·결항 편 없음"

    sky_map = {1: "맑음", 2: "구름조금", 3: "구름많음", 4: "흐림"}
    sky_str = sky_map.get(weather_info.get("sky"), "알 수 없음")
    pty_map = {0: "없음", 1: "비", 2: "비/눈", 3: "눈", 4: "소나기"}
    pty_str = pty_map.get(weather_info.get("pty", 0), "없음")

    prompt = f"""당신은 항공 기상 전문 AI 어시스턴트입니다.
아래 데이터를 분석하여 공항에서 가족을 마중 나가는 일반 시민이 이해하기 쉬운 한국어로 3~4문장의 종합 분석 코멘트를 작성해주세요.
전문 용어는 쉽게 풀어서 설명하고, 실용적인 조언을 포함해주세요.

[항공편 정보]
- 편명: {flight_info.get('callsign', '알 수 없음')}
- 출발지: {flight_info.get('dep', '알 수 없음')}
- 목적지: {flight_info.get('arr', '알 수 없음')}
- 현재 고도: {flight_info.get('alt', '알 수 없음')} ft
- 현재 속도: {flight_info.get('speed', '알 수 없음')} km/h
- 예상 도착: {flight_info.get('eta', '계산 중')}

[목적지 공항 현재 날씨]
- 기온: {weather_info.get('temp', '알 수 없음')}°C
- 하늘상태: {sky_str}
- 강수형태: {pty_str}
- 풍속: {weather_info.get('wind_speed', '알 수 없음')} m/s
- 습도: {weather_info.get('humidity', '알 수 없음')}%

[공항 지연·결항 현황]
{delay_text}

위 데이터를 바탕으로 기상이 항공편에 미치는 영향, 현재 운항 상태, 마중 나가는 분들을 위한 실용적인 조언을 포함하여 분석해주세요."""

    try:
        resp = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": ANTHROPIC_API_KEY,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-haiku-4-5-20251001",
                "max_tokens": 400,
                "messages": [{"role": "user", "content": prompt}]
            },
            timeout=15
        )
        result = resp.json()
        if "content" in result and result["content"]:
            return result["content"][0]["text"]
        err_msg = (result.get("error") or {}).get("message", "")
        print(f"[AI] status={resp.status_code} error={err_msg}")
        if "credit balance" in err_msg:
            return "⚠️ AI 분석 불가: Anthropic API 크레딧이 부족합니다. (console.anthropic.com → Plans & Billing에서 충전 필요)"
        return f"⚠️ AI 분석 결과를 가져오지 못했습니다. ({resp.status_code} {err_msg})"
    except Exception as e:
        return f"⚠️ AI 분석 오류: {str(e)}"


def get_weather_forecast(nx, ny):
    """기상청 초단기예보 - 향후 6시간"""
    now = time.localtime()
    base_date = time.strftime("%Y%m%d", now)
    hour = now.tm_hour
    minute = now.tm_min
    if minute < 30:
        hour -= 1
        if hour < 0:
            hour = 23
    base_time = f"{hour:02d}30"
    params = {
        "serviceKey": DATA_GO_KR_KEY, "pageNo": 1, "numOfRows": 60,
        "dataType": "JSON", "base_date": base_date, "base_time": base_time,
        "nx": nx, "ny": ny
    }
    forecasts = {}
    try:
        r = requests.get(
            "http://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getUltraSrtFcst",
            params=params, timeout=6
        )
        items = r.json().get("response", {}).get("body", {}).get("items", {}).get("item", [])
        for item in items:
            t = item.get("fcstTime", "")
            cat = item.get("category", "")
            val = item.get("fcstValue", "")
            if t not in forecasts:
                forecasts[t] = {"time": t}
            if cat == "T1H":   forecasts[t]["temp"] = float(val)
            elif cat == "PTY": forecasts[t]["pty"]  = int(float(val))
            elif cat == "SKY": forecasts[t]["sky"]  = int(float(val))
            elif cat == "RN1": forecasts[t]["rain"] = float(val)
            elif cat == "WSD": forecasts[t]["wind"] = float(val)
    except:
        pass
    return sorted(forecasts.values(), key=lambda x: x["time"])[:6]

def forecast_sky_icon(pty, sky):
    if pty == 1: return "🌧️"
    if pty == 2: return "🌨️"
    if pty == 3: return "❄️"
    if pty == 4: return "🌦️"
    if sky is None: return "🌤️"
    if sky <= 5:  return "☀️"
    if sky <= 8:  return "⛅"
    return "☁️"

# ── 헬퍼 ──
def sky_icon(pty, rain, wind_speed):
    if pty == 1: return "🌧️"
    if pty == 2: return "🌨️"
    if pty == 3: return "❄️"
    if pty == 4: return "🌦️"
    if rain and rain > 0: return "🌧️"
    if wind_speed and wind_speed > 10: return "💨"
    return "☀️"

def wind_arrow(deg):
    if deg is None: return "?"
    return ["↓", "↙", "←", "↖", "↑", "↗", "→", "↘"][round(deg / 45) % 8]

# ── 데이터 로딩 ──
with st.spinner(""):
    flights = get_flights()
    weather_data = get_weather_data()
    alerts = get_weather_alerts()

# fragment 안에서 접근할 수 있도록 session_state에 캐시
st.session_state["_flights_cache"] = flights

# ── 60초 자동 새로고침: 전체 실행 직후엔 건너뛰고, 60초 경과 시에만 앱 전체 재실행 ──
st.session_state["_last_full_run"] = time.time()

@st.fragment(run_every=60)
def auto_refresh():
    if time.time() - st.session_state["_last_full_run"] >= 55:
        st.rerun(scope="app")

auto_refresh()

# ── 세션 초기화 ──
if "callsign_input" not in st.session_state:
    st.session_state.callsign_input = ""
if "dest_airport" not in st.session_state:
    st.session_state.dest_airport = None
if "show_3d_flight" not in st.session_state:
    st.session_state.show_3d_flight = None
if "clicked_flight" not in st.session_state:
    st.session_state.clicked_flight = ""

# ── 헤더 ──
airborne    = [f for f in flights if len(f) > 8 and not f[8]]
on_ground   = [f for f in flights if len(f) > 8 and f[8]]
identified  = [f for f in flights if f[1] and f[1].strip()]
intl        = [f for f in flights if f[1] and (f[1][:2] not in ["KE","OZ","7C","BX","TW","RS","ZE","YP","4V","KJ","LJ","RF","석"])]

# 평균 고도·속도 계산 → 현황 카드 삭제로 제거

now_str = datetime.now(KST).strftime('%Y.%m.%d %H:%M')

# 수신 데이터 출처 ON(녹색)/OFF(짙은 회색): 이번 실행에서 실제로 받았는지 기준. OpenSky는 미사용이라 항상 OFF
def _src_badge(name, on):
    bg, fg = ("#2e7d32", "#ffffff") if on else ("#37474f", "#90a4ae")
    return (f'<span style="background:{bg};color:{fg};font-size:0.75rem;font-weight:600;'
            f'padding:3px 10px;border-radius:12px;">● {name} {"ON" if on else "OFF"}</span>')

src_badges = "".join([
    _src_badge("ADS-B · adsb.lol", bool(flights)),
    _src_badge("한국공항공사", bool(get_gw_schedule())),  # 캐시(5분)라 아래 지도용 호출과 중복 요청 없음
    _src_badge("기상청", any(w["temp"] is not None for w in weather_data)),
    _src_badge("Claude AI", False),  # AI 분석 당분간 OFF (원래: bool(ANTHROPIC_API_KEY))
    _src_badge("OpenSky", False),
])

st.markdown(f"""
<div class="sky-header">
    <div style="font-size:2.2rem;filter:drop-shadow(0 0 8px #4fc3f7);">✈️</div>
    <div style="flex:1;">
        <h1>SKYWATCH <span style="font-size:0.8rem;font-weight:600;color:#ffb74d;border:1px solid #ffb74d;border-radius:12px;padding:2px 10px;margin-left:10px;letter-spacing:0;vertical-align:middle;">Machine Learning 도착 예측 · 연구용</span></h1>
        <span>총 <b>{len(flights)}</b>대 &nbsp;·&nbsp; 공중 {len(airborne)} / 지상 {len(on_ground)} &nbsp;·&nbsp; 편명 식별 {len(identified)} &nbsp;·&nbsp; {now_str} KST</span>
        <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;">{src_badges}</div>
    </div>
</div>
""", unsafe_allow_html=True)

# ── 전문 지표 대시보드 ──
st.markdown("""
<style>
.dash-grid {
    display: grid;
    grid-template-columns: repeat(6, 1fr);
    gap: 10px;
    margin: 0 0 16px 0;
}
.dash-card {
    background: linear-gradient(135deg, #0c1e33, #0f2840);
    border: 1px solid #1a3a5c;
    border-radius: 10px;
    padding: 14px 12px;
    text-align: center;
    position: relative;
    overflow: hidden;
}
.dash-card::before {
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 2px;
    background: var(--accent, #4fc3f7);
}
.dash-card .dv { font-size: 1.6rem; font-weight: 700; color: var(--accent, #4fc3f7); line-height: 1.1; }
.dash-card .dl { font-size: 0.62rem; color: #5a8aaa; text-transform: uppercase; letter-spacing: 0.8px; margin-top: 4px; }
.dash-card .ds { font-size: 0.7rem; color: #7ab3d4; margin-top: 2px; }
.dash-divider { border: none; border-top: 1px solid #1a3a5c; margin: 0 0 14px 0; }
</style>
""", unsafe_allow_html=True)

# ── 지도 ──

# ── AI 기상·운항 종합 분석 패널 (fragment - 독립 렌더링) ──
@st.fragment
def ai_analysis_panel():
    st.markdown("---")
    st.markdown('<div class="section-title">🤖 AI 기상·운항 종합 분석</div>', unsafe_allow_html=True)

    ai_col1, ai_col2 = st.columns([3, 1])
    with ai_col1:
        st.markdown(
            '<div style="font-size:0.82rem;color:#7ab3d4;">편명을 검색한 뒤 아래 버튼을 누르면 Claude AI가 기상·운항 데이터를 종합 분석해드립니다.</div>',
            unsafe_allow_html=True
        )
    with ai_col2:
        run_ai = st.button("✨ AI 분석 실행", use_container_width=True)

    if run_ai:
        searched = st.session_state.get("searched_callsign", "")
        if not searched:
            st.warning("먼저 아래 편명 검색창에서 검색하거나 지도에서 항공기를 클릭해주세요.")
        else:
            with st.spinner("🤖 Claude AI가 분석 중입니다..."):
                f_info = {
                    "callsign": st.session_state.get("ai_callsign", searched),
                    "dep":      st.session_state.get("ai_dep", "알 수 없음"),
                    "arr":      st.session_state.get("ai_arr", "알 수 없음"),
                    "alt":      st.session_state.get("ai_alt", "알 수 없음"),
                    "speed":    st.session_state.get("ai_speed", "알 수 없음"),
                    "eta":      st.session_state.get("ai_eta", "계산 중"),
                }
                w_info = st.session_state.get("ai_weather", {})
                d_info = st.session_state.get("ai_delays", [])
                analysis = analyze_flight_weather_ai(f_info, w_info, d_info)
                st.session_state["ai_result"] = analysis

        if st.session_state.get("ai_result"):
            analysis_text = st.session_state["ai_result"]
            st.markdown(f"""
            <div style="
                background: linear-gradient(135deg, #0d2137, #1a3a5c);
                border: 1px solid #2E75B6;
                border-left: 5px solid #4fc3f7;
                border-radius: 12px;
                padding: 18px 20px;
                margin-top: 10px;
                font-size: 0.88rem;
                color: #e0e6f0;
                line-height: 1.8;
            ">
                <div style="font-size:0.75rem;color:#4fc3f7;margin-bottom:8px;">🤖 Claude AI 종합 분석 결과</div>
                {analysis_text}
            </div>
            """, unsafe_allow_html=True)


show_weather = False   # 기상 라벨 지도에서 제거
show_alert_toggle = False

# JS → Python 클릭 감지용 query param
clicked_from_url = st.query_params.get("flight", "")
if clicked_from_url and clicked_from_url != st.session_state.clicked_flight:
    st.session_state.clicked_flight = clicked_from_url
    st.session_state.callsign_input = clicked_from_url

# 공항 코드 → 한글명 (flights_js 변환에서 사용)
AIRPORT_KO = {
    "GMP": "김포", "ICN": "인천", "PUS": "김해", "CJU": "제주",
    "TAE": "대구", "CJJ": "청주", "KWJ": "광주", "RSU": "여수",
    "YNY": "양양", "USN": "울산", "WJU": "원주", "KPO": "포항",
    "HIN": "사천", "SHO": "속초", "MPK": "목포", "KUV": "군산",
    "MWX": "무안",
}
AIRPORT_COORDS = {a["iata"]: {"lat": a["lat"], "lon": a["lon"], "name": a["name"]}
                  for a in AIRPORTS}
DOMESTIC_IATA = set(AIRPORT_COORDS.keys())

def apt_ko(code):
    return AIRPORT_KO.get(str(code).upper(), code or "")

gw_schedule = get_gw_schedule()

# SkyWatch ETA(팝업 ML 표용): 하단 '비행 진행률'과 같은 거리÷속도 계산(calc_flight_progress) 재사용
# 시각은 KST로 직접 계산 (calc_flight_progress의 eta_time은 서버 시간대 기준이라 클라우드(UTC)에서 어긋남)
_APT_BY_IATA = {a["iata"]: a for a in AIRPORTS}
def _sw_eta(lat, lon, g, spd_kmh):
    if not g:
        return None
    prog = calc_flight_progress(lat, lon, _APT_BY_IATA.get(g.get("depCode")), _APT_BY_IATA.get(g.get("arrCode")), spd_kmh)
    if not prog or prog["eta_min"] is None:
        return None
    return (datetime.now(KST) + timedelta(minutes=prog["eta_min"])).strftime("%H:%M")

flights_js = []
for f in flights:
    try:
        lat, lon = f[6], f[5]
        if lat is None or lon is None: continue
        flight_no = normalize_flight_id(f[1]) if f[1] else ""
        orig_iata = (f[13] if len(f) > 13 else "") or ""
        dest_iata = (f[14] if len(f) > 14 else "") or ""
        orig_info = AIRPORT_COORDS.get(orig_iata.upper(), {})
        dest_info = AIRPORT_COORDS.get(dest_iata.upper(), {})
        flights_js.append({
            "callsign": f[1].strip() if f[1] else "미확인",
            "country": f[2] if f[2] else "알 수 없음",
            "lat": lat, "lon": lon,
            "altitude": f[7] if f[7] else 0,
            "speed": round((f[9] or 0) * 3.6),
            "heading": f[10] if f[10] else 0,
            "on_ground": f[8] if f[8] is not None else False,
            "desc": f[11] if len(f) > 11 else "",
            "icao": f[0] if f[0] else "",
            "reg": f[12] if len(f) > 12 else "",
            # ADS-B 출발/도착 공항 (airplanes.live orig/dest 필드)
            "orig": orig_iata.upper(),
            "dest": dest_iata.upper(),
            "origName": apt_ko(orig_iata.upper()) if orig_iata else "",
            "destName": apt_ko(dest_iata.upper()) if dest_iata else "",
            "origLat": orig_info.get("lat"),
            "origLon": orig_info.get("lon"),
            "destLat": dest_info.get("lat"),
            "destLon": dest_info.get("lon"),
            # 한국공항공사 GW 운항정보 (김포·제주 출도착편만, 없으면 None) → 김포·제주·김해·대구·청주·광주 국내선
            "flightNo": flight_no,
            "gw": gw_schedule.get(flight_no),
            "ml": ml_eta.predict(gw_schedule.get(flight_no), gw_schedule, datetime.now(KST).replace(tzinfo=None)),
            "swEta": _sw_eta(lat, lon, gw_schedule.get(flight_no), (f[9] or 0) * 3.6),
        })
    except:
        pass
print(f"[GW status] ADS-B 매칭 {sum(1 for x in flights_js if x['gw'])}편 / 전체 {len(flights_js)}대")

weather_js = []
for w in weather_data:
    if w["temp"] is None: continue
    weather_js.append({
        "name": w["name"], "lat": w["lat"], "lon": w["lon"],
        "temp": w["temp"], "rain": w["rain"] or 0,
        "wind_speed": w["wind_speed"] or 0, "wind_dir": w["wind_dir"] or 0,
        "humidity": w["humidity"] or 0,
        "icon": sky_icon(w.get("sky"), w.get("rain"), w.get("wind_speed")),
        "arrow": wind_arrow(w["wind_dir"]) if w["wind_dir"] is not None else "?"
    })

airports_js = [{"name": a["name"], "iata": a["iata"], "lat": a["lat"], "lon": a["lon"]} for a in AIRPORTS]

# 경로선용: 검색된 편명의 출발/도착 공항
tracked = st.session_state.get("tracked_flight_info", {})
route_json = json.dumps(tracked, ensure_ascii=False)

flights_json = json.dumps(flights_js, ensure_ascii=False)
weather_json = json.dumps(weather_js, ensure_ascii=False)
airports_json = json.dumps(airports_js, ensure_ascii=False)

# ── 국토부 항공편 정보 미리 로딩 ──

def is_domestic(dep_code, arr_code):
    """출발/도착 모두 국내공항이면 True"""
    return (dep_code.upper() in DOMESTIC_IATA and
            arr_code.upper() in DOMESTIC_IATA)

@st.cache_data(ttl=120)
def get_all_flight_schedule(callsigns):
    """편명별 출도착 정보 조회
    ※ 현재: search_flight_info가 빈 dict 반환 (ADS-B 방향 분석으로 대체)
    ※ 향후: TAGO/공항공사 API 활성화 시 정확한 데이터 제공
    """
    result = {}
    first_logged = False
    for cs in callsigns[:30]:
        try:
            items = search_flight_info(cs)
            if not items:
                continue
            item = items[0] if isinstance(items, list) else items

            if not first_logged:
                print(f"[SCHEDULE] {cs} 응답 필드: {list(item.keys())}")
                first_logged = True

            # 문서(p.5) TAGO 정확한 응답 필드
            dep_nm   = (item.get("depAirportNm") or "").strip()  # 출발공항 한글명
            arr_nm   = (item.get("arrAirportNm") or "").strip()  # 도착공항 한글명
            airline  = (item.get("airlineNm")    or "").strip()  # 항공사명
            dep_plan = (item.get("depPlandTime") or "").strip()  # 출발시간 YYYYMMDDHHmm
            arr_plan = (item.get("arrPlandTime") or "").strip()  # 도착시간 YYYYMMDDHHmm

            if not dep_nm and not arr_nm:
                continue

            # 한글 공항명 → IATA 코드 역탐색
            dep_code, arr_code = "", ""
            for iata, ko in AIRPORT_KO.items():
                if dep_nm and (ko == dep_nm or dep_nm in ko or ko in dep_nm):
                    dep_code = iata
                if arr_nm and (ko == arr_nm or arr_nm in ko or ko in arr_nm):
                    arr_code = iata

            dep_info = AIRPORT_COORDS.get(dep_code, {})
            arr_info = AIRPORT_COORDS.get(arr_code, {})

            result[cs] = {
                "depAirport":  dep_nm,
                "arrAirport":  arr_nm,
                "depCode":     dep_code,
                "arrCode":     arr_code,
                "depPlanTime": dep_plan,
                "arrPlanTime": arr_plan,
                "airline":     airline,
                "domestic":    True,  # TAGO는 국내선 전용
                "depLat":      dep_info.get("lat"),
                "depLon":      dep_info.get("lon"),
                "arrLat":      arr_info.get("lat"),
                "arrLon":      arr_info.get("lon"),
            }
            print(f"[TAGO-OK] {cs}: {dep_nm}({dep_code})→{arr_nm}({arr_code}) {airline}")
        except Exception as e:
            print(f"[ERR] schedule({cs}): {e}")

    return result

airborne_callsigns = [f[1].strip().upper() for f in flights if f[1] and f[1].strip() and not f[8]]
# TAGO vihicleId 샘플 출력으로 매칭 확인
_tago_cache = _load_tago_flights_cache()
if _tago_cache:
    _tago_sample = list(_tago_cache.keys())[:5]
    _cs_sample = airborne_callsigns[:5]
    print(f"[MATCH] TAGO 편명 샘플: {_tago_sample}")
    print(f"[MATCH] ADS-B 편명 샘플: {_cs_sample}")
flight_schedule = get_all_flight_schedule(tuple(airborne_callsigns))
flight_schedule_json = json.dumps(flight_schedule, ensure_ascii=False)

vworld_key = ""  # 데모: V-world 비활성 → OSM 기본 지도 (원래: VWORLD_API_KEY or "")
radar_img_url = get_radar_image_url()
map_html = f"""
<!DOCTYPE html>
<html>
<head>
    <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
    <style>
        body {{ margin:0; padding:0; background:#f5f7fa; }}
        #map {{ height:100vh; width:100%; border-radius:12px; background:#e8ecf0; }}
        #weatherCanvas {{
            position:absolute; top:0; left:0;
            width:100%; height:100%;
            pointer-events:none;
            z-index:500;
            border-radius:12px;
        }}
        /* 분할 화면: 왼쪽 지도(flex:1) + 오른쪽 운항 정보 패널(#infoPanel, 350px) */
        .map-wrap {{ position:relative; flex:1; min-width:0; height:100vh; border-radius:12px; overflow:hidden; }}
        #infoPanel {{ flex:0 0 350px; height:100vh; background:#fff; border-radius:12px; font-family:Arial,sans-serif; color:#263238; overflow:hidden; display:flex; flex-direction:column; }}
        /* 위: 김포↔제주 목록(최대 10편, 5줄 높이 + 스크롤) / 아래: 선택한 비행기 상세·ML */
        #flightList {{ flex:none; border-bottom:2px solid #e3eaf2; }}
        #flightList .list-scroll {{ max-height:190px; overflow-y:auto; }}
        #flightDetail {{ flex:1; min-height:0; overflow-y:auto; }}
        #infoPanel tr.sw-row {{ cursor:pointer; }}
        #infoPanel tr.sw-row:hover {{ background:#f0f7ff; }}
        .weather-label {{
            background: rgba(255,255,255,0.88);
            border: 1px solid #b0c8e0;
            border-radius: 8px;
            padding: 5px 9px;
            font-size: 11px;
            font-family: Arial, sans-serif;
            color: #2c3e50;
            white-space: nowrap;
            box-shadow: 0 2px 6px rgba(0,0,0,0.15);
        }}
        .weather-label b {{ color: #1a5276; }}
        .airport-label {{
            background: rgba(13,27,42,0.8);
            border: 1px solid rgba(79,195,247,0.45);
            border-radius: 4px;
            padding: 2px 5px 2px 3px;
            font-size: 9px;
            font-family: Arial, sans-serif;
            color: #4fc3f7;
            white-space: nowrap;
            font-weight: 700;
            display: flex;
            align-items: center;
            gap: 3px;
        }}
        .leaflet-popup-content-wrapper {{
            background: #fff !important;
            border: 1px solid #c5d8ea !important;
            color: #2c3e50 !important;
            border-radius: 10px !important;
            box-shadow: 0 4px 16px rgba(0,0,0,0.15) !important;
            padding: 0 !important;
        }}
        .leaflet-popup-content {{ margin: 0 !important; }}
        .leaflet-popup-tip {{ background: #fff !important; }}
        .leaflet-popup-close-button {{ color: #555 !important; top:8px !important; right:10px !important; font-size:18px !important; }}
        .legend-box {{
            position:absolute; bottom:10px; left:10px; z-index:1000;
            background:rgba(255,255,255,0.93); border:1px solid #cdd8e3;
            padding:10px 14px; border-radius:10px; font-size:11px; color:#2c3e50;
            box-shadow:0 2px 12px rgba(0,0,0,0.15);
            line-height: 1.8;
        }}
        .ctrl-box {{
            position:absolute; bottom:10px; right:10px; z-index:1000;
            background:rgba(255,255,255,0.93); border:1px solid #cdd8e3;
            padding:10px 14px; border-radius:10px; font-size:11px; color:#2c3e50;
            display:flex; flex-direction:column; gap:6px;
            box-shadow:0 2px 12px rgba(0,0,0,0.15);
        }}
        .ctrl-box label {{ display:flex; align-items:center; gap:7px; cursor:pointer; font-size:12px; color:#2c3e50; }}
        .ctrl-box input[type=checkbox] {{ accent-color:#1565c0; width:13px; height:13px; }}
        #clickNotice {{
            position:absolute; bottom:20px; right:20px; z-index:1000;
            background:rgba(21,101,192,0.9); border:1px solid #1565c0;
            padding:8px 14px; border-radius:10px; font-size:11px; color:#fff;
            display:none; animation: fadeout 3s forwards;
            box-shadow:0 2px 8px rgba(0,0,0,0.2);
        }}
        @keyframes fadeout {{ 0%{{opacity:1}} 70%{{opacity:1}} 100%{{opacity:0}} }}
        .plane-selected {{
            filter: drop-shadow(0 0 6px #4fc3f7) drop-shadow(0 0 12px #4fc3f7) !important;
        }}
    </style>
</head>
<body style="margin:0;padding:0;background:#0d1b2a;overflow:hidden;display:flex;gap:8px;">
<div class="map-wrap">
    <div id="map"></div>
    <canvas id="weatherCanvas"></canvas>
    <div class="ctrl-box">
        <label><input type="checkbox" id="showRadar" checked> 🛰️ 레이더</label>
        <label><input type="checkbox" id="showRain" checked> 🌧️ 강수</label>
        <label><input type="checkbox" id="showWind" checked> 💨 바람</label>
        <label><input type="checkbox" id="showPlanes" checked> ✈️ 항공기 · adsb.lol</label>
        <label><input type="checkbox" id="showAirports" checked> 🗼 공항</label>
        <label><input type="checkbox" id="showGw" checked> 🗂️ 운항정보 · 한국공항공사</label>
        <label><input type="checkbox" id="showMl" checked> 🤖 ML 예측 · 연구용 모델</label>
    </div>
    <div class="legend-box">
        <b style="color:#1565c0;letter-spacing:0.5px;">고도</b><br>
        <span style="color:#1565c0">✈</span> <span style="color:#444">8,000m+</span>&nbsp;&nbsp;
        <span style="color:#2e7d32">✈</span> <span style="color:#444">3~8km</span><br>
        <span style="color:#e65100">✈</span> <span style="color:#444">3,000m↓</span>&nbsp;
        <span style="color:#888">✈</span> <span style="color:#444">지상</span>
    </div>
    <div id="clickNotice">✈️ 편명 검색창에 자동 입력됩니다!</div>
</div>
<div id="infoPanel"><div id="flightList"></div><div id="flightDetail"></div></div>

<script>
var map = L.map('map', {{zoomControl:true, scrollWheelZoom:false, zoomSnap:0.5}}).setView([36.5, 127.5], 7);  // 휠 확대·축소 끔 → +/− 버튼만
// 처음 화면: 한반도 남쪽, 김포~제주 노선 위주
// → 창 크기에 따라 달라지던 fitBounds 대신 고정(중심·줌 7.5: 높이 760px에 김포~제주가 세로로 가득)
map.setView([35.5, 127.4], 7.5);

// 60초 새로고침 후에도 보던 위치·줌 유지
// (저장 키 _v2: 예전 키에 남은 전국 보기 대신 새 기본 화면부터 시작)
try {{
    var savedView = JSON.parse(sessionStorage.getItem('sw_map_view_v3') || 'null');  // v3: 고정 기본 화면으로 다시 시작
    if(savedView) map.setView([savedView.lat, savedView.lng], savedView.zoom);
}} catch(e) {{}}
map.on('moveend', function() {{
    try {{
        var c = map.getCenter();
        sessionStorage.setItem('sw_map_view_v3', JSON.stringify({{lat:c.lat, lng:c.lng, zoom:map.getZoom()}}));
    }} catch(e) {{}}
}});

// ── 타일: V-World 배경지도 (국토교통부) ──
var vworldKey = "{vworld_key}";

// OSM을 기본으로 먼저 로드 (항상 표시 보장)
var osmLayer = L.tileLayer('https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
    attribution: '&copy; OpenStreetMap contributors',
    maxZoom: 19,
    opacity: 1,
}});
osmLayer.addTo(map);

// V-World 키가 있으면 위에 덮어씌우기
if(vworldKey) {{
    var vworldLayer = L.tileLayer(
        'https://api.vworld.kr/req/wmts/1.0.0/' + vworldKey + '/Base/{{z}}/{{y}}/{{x}}.png',
        {{
            attribution: '&copy; <a href="https://www.vworld.kr">V-World (국토교통부)</a>',
            maxZoom: 19,
            tileSize: 256,
            errorTileUrl: '',
        }}
    );
    var vworldOk = false;
    vworldLayer.on('tileload', function() {{
        if(!vworldOk) {{
            vworldOk = true;
            osmLayer.remove(); // V-World 성공 시 OSM 제거
        }}
    }});
    vworldLayer.addTo(map);
}}

// ── 기상청 레이더 오버레이 ──
var radarImgUrl = "{radar_img_url}";
var radarLayer = null;

function addRadarOverlay(url) {{
    if(!url) return;
    // 한반도 bbox (WGS84)
    var bounds = [[33.0, 124.0], [38.5, 130.5]];
    if(radarLayer) map.removeLayer(radarLayer);
    radarLayer = L.imageOverlay(url, bounds, {{
        opacity: 0.55,
        interactive: false,
        zIndex: 400,
    }});
    if(document.getElementById('showRadar') && document.getElementById('showRadar').checked) {{
        radarLayer.addTo(map);
    }}
}}

if(radarImgUrl) addRadarOverlay(radarImgUrl);

// 레이더 체크박스 이벤트
document.addEventListener('DOMContentLoaded', function() {{
    var cb = document.getElementById('showRadar');
    if(cb) cb.addEventListener('change', function() {{
        if(!radarLayer) return;
        if(this.checked) radarLayer.addTo(map);
        else map.removeLayer(radarLayer);
    }});
}});

// 한국 경계선
fetch('https://raw.githubusercontent.com/southkorea/southkorea-maps/master/kostat/2018/json/skorea-provinces-2018-geo.json')
    .then(function(r) {{ return r.json(); }})
    .then(function(data) {{
        L.geoJSON(data, {{
            style: function() {{
                return {{ color:'#27ae60', weight:1.5, fillOpacity:0.03, fillColor:'#27ae60', opacity:0.8 }};
            }}
        }}).addTo(map);
    }}).catch(function(e) {{ console.log('GeoJSON 오류:', e); }});

var flightsData = {flights_json};
var weatherData = {weather_json};
var airportsData = {airports_json};
var flightSchedule = {flight_schedule_json};
var routeData = {route_json};
var showWeather = {'true' if show_weather else 'false'};
var planes = {{}};
var selectedCallsign = '';
var routeLayer = null;

// ── JS 직접 adsb.lol fetch (CORS 허용, 클라우드 차단 없음) ──
function fetchFlightsFromBrowser() {{
    var url = 'https://api.adsb.lol/v2/point/34.5/127.5/600';
    fetch(url)
    .then(function(r) {{ return r.json(); }})
    .then(function(data) {{
        var acList = data.ac || [];
        if(acList.length === 0) return;
        console.log('[JS adsb.lol] 수신:', acList.length, '대');
        var newFlights = [];
        acList.forEach(function(ac) {{
            if(ac.lat == null || ac.lon == null) return;
            var lat = parseFloat(ac.lat);
            var lon = parseFloat(ac.lon);
            if(lat < 33 || lat > 39 || lon < 124 || lon > 132) return;
            var onGround = (ac.alt_baro === 'ground');
            var altM = onGround ? 0 : (parseFloat(ac.alt_baro) || 0) * 0.3048;
            var spdKmh = Math.round((parseFloat(ac.gs) || 0) * 1.852);
            var icao = (ac.hex || '').toLowerCase();
            newFlights.push({{
                callsign: (ac.flight || '').trim() || '미확인',
                country: ac.r || '',
                lat: lat, lon: lon,
                altitude: altM,
                speed: spdKmh,
                heading: parseFloat(ac.track) || 0,
                on_ground: onGround,
                desc: ac.desc || '', icao: icao, reg: ac.r || '',
                orig: ac.orig || ac.from || '',
                dest: ac.dest || ac.to || '',
                origName: '', destName: '',
                origLat: null, origLon: null,
                destLat: null, destLon: null,
            }});
        }});
        if(newFlights.length > 0) {{
            var existing = {{}};
            flightsData.forEach(function(f) {{ existing[f.icao] = true; }});
            newFlights.forEach(function(f) {{
                if(!existing[f.icao]) flightsData.push(f);
            }});
            updateFlights(flightsData);
            console.log('[JS adsb.lol] 총:', flightsData.length, '대');
        }}
    }})
    .catch(function(e) {{ console.log('[JS adsb.lol] 오류:', e); }});
}}

// 지도 로드 후 JS fetch 실행
// setTimeout(fetchFlightsFromBrowser, 2000);  // 데모: adsb.lol CORS 미허용 → 서버(Python)에서 60초 캐시로 수신

// ── 비행 경로선 그리기 ──
function drawRoute(route) {{
    // 기존 항적 레이어 그룹 전체 제거
    if(routeLayer) {{ map.removeLayer(routeLayer); routeLayer = null; }}
    if(!route || !route.dep_lat || !route.arr_lat) return;

    var dep = [route.dep_lat, route.dep_lon];
    var arr = [route.arr_lat, route.arr_lon];
    var cur = route.cur_lat ? [route.cur_lat, route.cur_lon] : null;

    // LayerGroup으로 묶어서 한번에 삭제 가능하게
    routeLayer = L.layerGroup().addTo(map);

    // 지나온 경로 (회색 점선)
    if(cur) {{
        L.polyline([dep, cur], {{
            color:'#90a4ae', weight:3, dashArray:'6,5', opacity:0.75
        }}).addTo(routeLayer);
    }}
    // 남은 경로 (하늘색 실선)
    L.polyline([cur || dep, arr], {{
        color:'#4fc3f7', weight:3, dashArray:'10,6', opacity:0.9
    }}).addTo(routeLayer);

    // 출발 마커 🛫
    L.marker(dep, {{icon: L.divIcon({{
        className:'',
        html:'<div style="background:#1565c0;color:#fff;border-radius:50%;width:30px;height:30px;display:flex;align-items:center;justify-content:center;font-size:14px;box-shadow:0 2px 8px rgba(0,0,0,0.4);">🛫</div>',
        iconAnchor:[15,15]
    }})}}).bindTooltip('<b>' + (route.dep_name||'출발') + '</b>', {{permanent:true, direction:'top', className:''}}).addTo(routeLayer);

    // 도착 마커 🛬
    L.marker(arr, {{icon: L.divIcon({{
        className:'',
        html:'<div style="background:#c62828;color:#fff;border-radius:50%;width:30px;height:30px;display:flex;align-items:center;justify-content:center;font-size:14px;box-shadow:0 2px 8px rgba(0,0,0,0.4);">🛬</div>',
        iconAnchor:[15,15]
    }})}}).bindTooltip('<b>' + (route.arr_name||'도착') + '</b>', {{permanent:true, direction:'top', className:''}}).addTo(routeLayer);

    // 출발→목적지 전체가 보이도록 줌
    map.fitBounds([dep, arr], {{padding:[60,60]}});
}}

// 초기 로드 시 경로 그리기
if(routeData && routeData.dep_lat) {{
}}

// ── 공항 마커 ──
var airportMarkers = [];
airportsData.forEach(function(a) {{
    var icon = L.divIcon({{
        className: '',
        html: '<div class="airport-label"><svg width="14" height="14" viewBox="0 0 100 100" fill="none" xmlns="http://www.w3.org/2000/svg" style="flex-shrink:0;"><rect x="38" y="55" width="12" height="35" fill="#4fc3f7"/><rect x="28" y="45" width="32" height="12" fill="#4fc3f7" rx="2"/><rect x="34" y="30" width="20" height="16" fill="#4fc3f7" rx="2"/><rect x="42" y="18" width="4" height="14" fill="#81c784"/><rect x="36" y="16" width="16" height="4" fill="#81c784" rx="1"/><path d="M58 62 L82 55 L85 58 L70 65 L85 72 L82 75 L58 68 Z" fill="#b0bec5"/></svg><span style="font-size:9px;font-weight:700;">' + a.iata + '</span></div>',
        iconAnchor: [20, 12]
    }});
    var m = L.marker([a.lat, a.lon], {{icon:icon}})
        .bindPopup(
            '<div style="font-family:Arial;color:#e0e6f0;min-width:140px;">' +
            '<b style="color:#4fc3f7">🏢 ' + a.name + '</b><br>' +
            '<span style="color:#7ab3d4">IATA: ' + a.iata + '</span>' +
            '</div>'
        ).addTo(map);
    airportMarkers.push(m);
}});

document.getElementById('showAirports').addEventListener('change', function() {{
    var show = this.checked;
    airportMarkers.forEach(function(m) {{
        if(show) map.addLayer(m); else map.removeLayer(m);
    }});
}});

// ── 항공기 체크박스 ──
document.getElementById('showPlanes').addEventListener('change', function() {{
    var show = this.checked;
    Object.keys(planes).forEach(function(key) {{
        if(show) map.addLayer(planes[key].marker);
        else map.removeLayer(planes[key].marker);
    }});
}});

// ── 날씨(강수/바람) 체크박스 ──
document.getElementById('showRain').addEventListener('change', function() {{
    // clearRect로 즉시 지우고 다음 프레임에서 drawWeather가 알아서 처리
    if(!this.checked) {{
        drops.forEach(function(d) {{ d.alpha = 0; }});
    }} else {{
        drops.forEach(function(d) {{ d.alpha = 0.25 + Math.random()*0.3; }});
    }}
}});
document.getElementById('showWind').addEventListener('change', function() {{
    if(!this.checked) {{
        windParticles.forEach(function(p) {{ p.age = p.maxAge; }});
    }} else {{
        windParticles.forEach(function(p) {{ p.age = 0; }});
    }}
}});

// ── 운항정보 / ML 예측 체크박스: 열려 있는 팝업을 바로 다시 그림 ──
['showGw', 'showMl'].forEach(function(id) {{
    document.getElementById(id).addEventListener('change', function() {{ refreshSidePanel(); }});
}});

// ── 항공기 ──
function getColor(alt, on_ground) {{
    if(on_ground) return '#9e9e9e';
    if(alt > 8000) return '#0d47a1';
    if(alt > 3000) return '#1b5e20';
    return '#bf360c';
}}

function getPlaneIcon(heading, color, isSelected, onGround) {{
    var glow = isSelected
        ? 'filter:drop-shadow(0 0 8px '+color+') drop-shadow(0 0 16px '+color+');'
        : 'filter:drop-shadow(1px 1px 3px rgba(0,0,0,0.7));';
    var size   = isSelected ? '28px' : (onGround ? '18px' : '22px');
    var boxSz  = isSelected ? 32 : (onGround ? 22 : 26);
    var opacity = onGround ? '0.75' : '1';
    var border  = isSelected ? 'outline:2px solid '+color+';border-radius:50%;' : '';
    return L.divIcon({{
        className: '',
        html: '<div style="transform:rotate('+(heading-90)+'deg);font-size:'+size+';color:'+color+';opacity:'+opacity+';'+glow+border+'width:'+boxSz+'px;height:'+boxSz+'px;display:flex;align-items:center;justify-content:center;transition:all 0.3s;">✈</div>',
        iconSize: [boxSz, boxSz], iconAnchor: [boxSz/2, boxSz/2]
    }});
}}

// ── 항공사 코드 → 로고/색상 매핑 ──
var airlineMap = {{
    'KE': {{name:'대한항공',    color:'#003087', logo:'https://content.airhex.com/content/logos/airlines_KE_50_50_s.png'}},
    'OZ': {{name:'아시아나',    color:'#e31837', logo:'https://content.airhex.com/content/logos/airlines_OZ_50_50_s.png'}},
    '7C': {{name:'제주항공',    color:'#ff6600', logo:'https://content.airhex.com/content/logos/airlines_7C_50_50_s.png'}},
    'LJ': {{name:'진에어',      color:'#0033a0', logo:'https://content.airhex.com/content/logos/airlines_LJ_50_50_s.png'}},
    'BX': {{name:'에어부산',    color:'#00539b', logo:'https://content.airhex.com/content/logos/airlines_BX_50_50_s.png'}},
    'TW': {{name:'티웨이',      color:'#e4002b', logo:'https://content.airhex.com/content/logos/airlines_TW_50_50_s.png'}},
    'RS': {{name:'에어서울',    color:'#ff6600', logo:'https://content.airhex.com/content/logos/airlines_RS_50_50_s.png'}},
    'ZE': {{name:'이스타항공',  color:'#ff6200', logo:'https://content.airhex.com/content/logos/airlines_ZE_50_50_s.png'}},
    'RF': {{name:'에어인천',    color:'#003087', logo:''}},
    'NH': {{name:'ANA',        color:'#13448f', logo:'https://content.airhex.com/content/logos/airlines_NH_50_50_s.png'}},
    'JL': {{name:'JAL',        color:'#e60012', logo:'https://content.airhex.com/content/logos/airlines_JL_50_50_s.png'}},
    'CX': {{name:'캐세이퍼시픽',color:'#006564', logo:'https://content.airhex.com/content/logos/airlines_CX_50_50_s.png'}},
    'CA': {{name:'중국국제항공',color:'#e31837', logo:'https://content.airhex.com/content/logos/airlines_CA_50_50_s.png'}},
    'MU': {{name:'중국동방항공',color:'#004b97', logo:'https://content.airhex.com/content/logos/airlines_MU_50_50_s.png'}},
    'SQ': {{name:'싱가포르항공',color:'#004b87', logo:'https://content.airhex.com/content/logos/airlines_SQ_50_50_s.png'}},
    'TG': {{name:'타이항공',    color:'#4b0082', logo:'https://content.airhex.com/content/logos/airlines_TG_50_50_s.png'}},
    'UA': {{name:'유나이티드',  color:'#003087', logo:'https://content.airhex.com/content/logos/airlines_UA_50_50_s.png'}},
    'AA': {{name:'아메리칸',    color:'#e31837', logo:'https://content.airhex.com/content/logos/airlines_AA_50_50_s.png'}},
    'EK': {{name:'에미레이트',  color:'#c60c30', logo:'https://content.airhex.com/content/logos/airlines_EK_50_50_s.png'}},
    'QR': {{name:'카타르항공',  color:'#5c0632', logo:'https://content.airhex.com/content/logos/airlines_QR_50_50_s.png'}},
}};

function getAirlineInfo(callsign) {{
    if(!callsign) return {{name:'', color:'#1565c0', logo:''}};
    var code = callsign.replace(/[0-9]/g,'').substring(0,2).toUpperCase();
    return airlineMap[code] || {{name:'', color:'#1565c0', logo:''}};
}}

function makePopup(f) {{
    var altFt = Math.round(f.altitude * 3.28084);
    var statusColor = f.on_ground ? "#757575" : "#2e7d32";
    var statusTxt   = f.on_ground ? "🛬 지상 대기" : "✈️ 비행 중";
    var al = getAirlineInfo(f.callsign);
    // ADS-B 실제 데이터 있을 때만 표시, 없으면 미확인
    var depLabel = (f.orig && f.orig.length >= 3) ? (f.origName || f.orig) : "미확인";
    var arrLabel = (f.dest && f.dest.length >= 3) ? (f.destName || f.dest) : "미확인";
    var nameHtml = (al.name || f.desc || "");

    var logoHtml = "";
    if(al.logo) {{
        logoHtml = "<img src=" + al.logo + " style=width:32px;height:32px;object-fit:contain;border-radius:4px;background:#fff;padding:2px; onerror=this.remove()>";
    }}

    var html = "";
    html += "<div style=font-family:Arial,sans-serif;min-width:240px;max-width:280px;border-radius:12px;overflow:hidden;box-shadow:0 4px 20px rgba(0,0,0,0.2);>";
    html += "<div style=background:" + al.color + ";padding:10px 14px;display:flex;align-items:center;justify-content:space-between;>";
    html += "<div>";
    html += "<div style=font-size:15px;font-weight:700;color:#fff;letter-spacing:1px;>" + f.callsign + "</div>";
    if(nameHtml) html += "<div style=font-size:11px;color:rgba(255,255,255,0.85);margin-top:2px;>" + nameHtml + "</div>";
    html += "</div>";
    html += logoHtml;
    html += "</div>";
    html += "<div style=padding:10px 14px;background:#fff;>";
    html += "<div style=display:flex;align-items:center;justify-content:space-between;margin-bottom:10px;>";
    html += "<div style=text-align:center;><div style=font-size:18px;font-weight:700;color:#333;>" + depLabel + "</div><div style=font-size:10px;color:#888;>출발</div></div>";
    html += "<div style=font-size:20px;color:" + al.color + ";>✈</div>";
    html += "<div style=text-align:center;><div style=font-size:18px;font-weight:700;color:#333;>" + arrLabel + "</div><div style=font-size:10px;color:#888;>도착</div></div>";
    html += "</div>";
    html += "<div style=display:grid;grid-template-columns:1fr 1fr 1fr;gap:5px;margin-bottom:8px;>";
    html += "<div style=background:#e3f2fd;border-radius:6px;padding:6px;text-align:center;><div style=font-size:12px;font-weight:700;color:#1565c0;>" + Math.round(f.altitude) + "m</div><div style=font-size:9px;color:#888;>" + altFt + "ft</div></div>";
    html += "<div style=background:#e8f5e9;border-radius:6px;padding:6px;text-align:center;><div style=font-size:12px;font-weight:700;color:#2e7d32;>" + Math.round(f.speed) + "</div><div style=font-size:9px;color:#888;>km/h</div></div>";
    html += "<div style=background:#fff3e0;border-radius:6px;padding:6px;text-align:center;><div style=font-size:12px;font-weight:700;color:#e65100;>" + Math.round(f.heading) + "°</div><div style=font-size:9px;color:#888;>방향</div></div>";
    html += "</div>";
    html += "<div style=font-size:11px;color:#555;border-top:1px solid #eee;padding-top:6px;display:flex;justify-content:space-between;>";
    html += "<span>🌏 " + f.country + "</span>";
    html += "<span style=color:" + statusColor + ";font-weight:600;>" + statusTxt + "</span>";
    html += "</div></div>";
    html += "<div style=padding:8px 14px 10px;background:#f8f9fa;border-top:1px solid #eee;>";
    html += "<div style=background:" + al.color + ";border-radius:8px;padding:8px;font-size:12px;color:#fff;cursor:pointer;font-weight:600;text-align:center; title=" + f.callsign + " onclick=window._selectFlight(this)>";
    html += "🔍 " + f.callsign + " 상세 검색</div></div></div>";
    return html;
}}
// 방향 기반 목적지 추정 함수 (개선버전)
function estimateDestination(f) {{
    if(!f || !f.lat || !f.lon || !f.heading) return null;

    // 고도 기반 최소 예상 거리 (순항 중이면 목적지가 멀다)
    var altM = f.altitude || 0;
    var minDist = altM > 6000 ? 150 : (altM > 3000 ? 80 : 30);
    var maxDist = 1500;
    var angleTol = altM > 6000 ? 35 : 50;  // 순항 중엔 방향이 더 정확

    var best = null, bestScore = 9999;
    airportsData.forEach(function(a) {{
        var dy = a.lat - f.lat, dx = a.lon - f.lon;
        var dist = Math.sqrt(dy*dy + dx*dx) * 111;
        if(dist < minDist || dist > maxDist) return;

        var angleTo = (Math.atan2(dx, dy) * 180 / Math.PI + 360) % 360;
        var diff = Math.abs(((angleTo - f.heading + 180) % 360) - 180);
        if(diff > angleTol) return;

        // 각도 오차 위주, 거리는 보조
        var score = diff * 2.0 + (dist / 100);
        if(score < bestScore) {{
            bestScore = score;
            best = a;
        }}
    }});
    return best;
}}

window._selectFlight = function(el) {{
    selectFlight(el.getAttribute('title') || '');
}};

// 상위 페이지 편명 입력창에 채우고 검색 버튼 한 번 누름. 첫 로드 때 입력창이 아직 없으면 1초 간격으로 재시도
function fillSearch(fillNo, tries) {{
    try {{
        var inp = window.parent.document.querySelector('input[aria-label="편명 입력"]');
        if(!inp) {{
            if(tries > 0) setTimeout(function() {{ fillSearch(fillNo, tries - 1); }}, 1000);
            return;
        }}
        var setter = Object.getOwnPropertyDescriptor(window.parent.HTMLInputElement.prototype, 'value').set;
        setter.call(inp, fillNo);
        inp.dispatchEvent(new window.parent.Event('input', {{bubbles: true}}));
        // → 선택하면 검색 버튼도 한 번 자동으로 누름 (입력값 반영 뒤 클릭)
        var form = inp.closest('[data-testid="stForm"]');
        var btn = form && form.querySelector('button');
        if(btn) setTimeout(function() {{ btn.click(); }}, 100);
    }} catch(e) {{}}
}}

function selectFlight(callsign) {{
    // 이전 선택 해제
    if(selectedCallsign && planes[selectedCallsign]) {{
        var old = planes[selectedCallsign];
        old.marker.setIcon(getPlaneIcon(old.heading, getColor(old.altitude, old.on_ground), false));
    }}
    selectedCallsign = callsign;
    if(planes[callsign]) {{
        var p = planes[callsign];
        p.marker.setIcon(getPlaneIcon(p.heading, getColor(p.altitude, p.on_ground), true));
    }}
    // sessionStorage로 편명 전달 (깜빡임 없이 fragment에서 감지)
    try {{
        sessionStorage.setItem('sw_clicked_flight', callsign);
        sessionStorage.setItem('sw_click_ts', Date.now().toString());
    }} catch(e) {{}}
    // parent query param도 병행 (폴백)
    // → 60초 자동 갱신 때 검색이 자동 실행돼서 중단. 대신 상위 페이지의 편명 입력창에 직접 채움 (검색은 사용자가 버튼으로)
    var fd0 = flightsData.find(function(f) {{ return f.callsign === callsign; }});
    fillSearch((fd0 && fd0.flightNo) || callsign, 5);
    var notice = document.getElementById('clickNotice');
    notice.innerHTML = '✈️ <b>' + callsign + '</b> 클릭됨 — 아래 검색창에 편명이 입력됩니다';
    notice.style.display = 'block';
    notice.style.animation = 'none';
    notice.offsetHeight;
    notice.style.animation = 'fadeout 4s forwards';
    setTimeout(function(){{ notice.style.display='none'; }}, 4000);
}}

function predictPosition(lat, lon, speedKmh, headingDeg, seconds) {{
    var R = 6371, d = (speedKmh * seconds / 3600) / R, hdg = headingDeg * Math.PI / 180;
    var lat1 = lat * Math.PI / 180, lon1 = lon * Math.PI / 180;
    var lat2 = Math.asin(Math.sin(lat1) * Math.cos(d) + Math.cos(lat1) * Math.sin(d) * Math.cos(hdg));
    var lon2 = lon1 + Math.atan2(Math.sin(hdg) * Math.sin(d) * Math.cos(lat1), Math.cos(d) - Math.sin(lat1) * Math.sin(lat2));
    return {{lat: lat2 * 180 / Math.PI, lon: lon2 * 180 / Math.PI}};
}}

function updateFlights(data) {{
    var newKeys = new Set();
    data.forEach(function(f) {{
        if(!f.lat || !f.lon) return;
        var key = f.callsign; newKeys.add(key);
        var color = getColor(f.altitude, f.on_ground);
        var isSelected = (key === selectedCallsign);
        // var popup = makePopup(f); // 미니 패널 방식으로 대체
        if(planes[key]) {{
            planes[key].lat = f.lat; planes[key].lon = f.lon;
            planes[key].speed = f.speed; planes[key].heading = f.heading;
            planes[key].altitude = f.altitude; planes[key].on_ground = f.on_ground;
            planes[key].marker.setIcon(getPlaneIcon(f.heading, color, isSelected, f.on_ground));
            // popup 업데이트 없음 (미니 패널 방식 사용)
        }} else {{
            var marker = L.marker([f.lat, f.lon], {{icon: getPlaneIcon(f.heading, color, isSelected, f.on_ground)}})
                .bindTooltip('<b style="color:#4fc3f7">' + f.callsign + '</b><br>' +
                    '고도 ' + Math.round(f.altitude).toLocaleString() + 'm · 속도 ' + Math.round(f.speed) + 'km/h · 방향 ' + Math.round(f.heading) + '°',
                    {{direction:'top', className:''}});
            // 클릭 이벤트: 편명 자동 검색
            marker.on('click', function() {{
                selectFlight(key);
            }});
            if(document.getElementById('showPlanes').checked) marker.addTo(map);
            planes[key] = {{
                marker: marker,
                lat: f.lat, lon: f.lon, speed: f.speed,
                heading: f.heading, altitude: f.altitude, on_ground: f.on_ground
            }};
        }}
    }});
    Object.keys(planes).forEach(function(key) {{
        if(!newKeys.has(key)) {{ map.removeLayer(planes[key].marker); delete planes[key]; }}
    }});
}}

function tickMovement() {{
    if(!document.getElementById('showPlanes').checked) return;
    Object.keys(planes).forEach(function(key) {{
        var p = planes[key];
        if(p.on_ground || p.speed < 10) return;
        var next = predictPosition(p.lat, p.lon, p.speed, p.heading, 1);
        p.lat = next.lat; p.lon = next.lon;
        p.marker.setLatLng([p.lat, p.lon]);
    }});
}}

updateFlights(flightsData);
setInterval(tickMovement, 1000);

// 깜박임 방지: 지도는 그대로 두고, 부모 페이지 숨은 칸(#sw-live)의 최신 데이터로 항공기·날씨·레이더만 갱신
var _lastLiveText = '';
setInterval(function() {{
    try {{
        var el = window.parent.document.getElementById('sw-live');
        if(!el || !el.textContent || el.textContent === _lastLiveText) return;
        _lastLiveText = el.textContent;
        var live = JSON.parse(_lastLiveText);
        flightsData = live.flights;
        updateFlights(flightsData);
        refreshSidePanel();
        weatherData = live.weather;
        rainZones = calcRainZones(weatherData);
        calcAvgWind(weatherData);
        initDrops();
        if(live.radar && live.radar !== radarImgUrl) {{
            radarImgUrl = live.radar;
            addRadarOverlay(radarImgUrl);
        }}
    }} catch(e) {{}}
}}, 3000);

// 날씨 라벨 제거됨 (하단 패널에서 표시)

// ── 기상 애니메이션 Canvas ──
var cvs = document.getElementById('weatherCanvas');
var ctx = cvs.getContext('2d');

function resizeCanvas() {{ cvs.width = cvs.offsetWidth; cvs.height = cvs.offsetHeight; }}
resizeCanvas();

function latLonToXY(lat, lon) {{
    var point = map.latLngToContainerPoint([lat, lon]);
    return {{x: point.x, y: point.y}};
}}

// 처음 로드 + 60초 데이터 갱신 때 다시 계산하도록 함수로 묶음
function calcRainZones(data) {{
var zones = data.filter(function(w) {{
    return w.rain > 0 || w.wind_speed > 5;
}}).map(function(w) {{
    return {{lat:w.lat, lon:w.lon, intensity:Math.min(w.rain/5,1)+0.2, wind_speed:w.wind_speed, wind_dir:w.wind_dir}};
}});
if(zones.length === 0) {{
    zones = [
        {{lat:33.5,lon:126.5,intensity:0.3,wind_speed:3,wind_dir:315}},
        {{lat:34.8,lon:128.5,intensity:0.25,wind_speed:2.5,wind_dir:300}},
    ];
}}
return zones;
}}
var rainZones = calcRainZones(weatherData);

var drops = [];
function initDrops() {{
    drops = [];
    rainZones.forEach(function(z) {{
        var xy = latLonToXY(z.lat, z.lon);
        var r = 80 + z.intensity * 60;
        var count = Math.floor(z.intensity * 80);
        for(var i=0; i<count; i++) {{
            var angle = Math.random()*Math.PI*2;
            var dist = Math.random()*r;
            drops.push({{
                x: xy.x + Math.cos(angle)*dist,
                y: Math.random()*cvs.height,
                speed: 2.5 + Math.random()*3,
                len: 8 + Math.random()*10,
                alpha: 0.2 + Math.random()*0.4,
                zone: z,
                radius: r
            }});
        }}
    }});
}}

var windParticles = [];
function initWind() {{
    windParticles = [];
    for(var i=0; i<120; i++) {{
        windParticles.push({{
            x: Math.random()*cvs.width,
            y: Math.random()*cvs.height,
            age: Math.floor(Math.random()*80),
            maxAge: 60 + Math.floor(Math.random()*50)
        }});
    }}
}}

var t = 0;
var avgWindDir = 315, avgWindSpd = 3;
function calcAvgWind(data) {{
if(data.length > 0) {{
    var totalU=0, totalV=0;
    data.forEach(function(w) {{
        var rad = w.wind_dir * Math.PI/180;
        totalU += Math.sin(rad)*w.wind_speed;
        totalV += Math.cos(rad)*w.wind_speed;
    }});
    avgWindDir = Math.atan2(totalU/data.length, totalV/data.length)*180/Math.PI;
    avgWindSpd = Math.sqrt(totalU*totalU+totalV*totalV)/data.length;
}}
}}
calcAvgWind(weatherData);

function windU(x,y,t) {{
    return (Math.sin(avgWindDir*Math.PI/180) + Math.sin(y*0.008+t*0.01)*0.3) * avgWindSpd * 0.15;
}}
function windV(x,y,t) {{
    return (Math.cos(avgWindDir*Math.PI/180) + Math.cos(x*0.006+t*0.008)*0.3) * avgWindSpd * 0.12;
}}

map.on('moveend zoomend', function() {{ resizeCanvas(); initDrops(); initWind(); }});
initDrops(); initWind();

function drawWeather() {{
    ctx.clearRect(0,0,cvs.width,cvs.height);
    var showRainCk = document.getElementById('showRain').checked;
    var showWindCk = document.getElementById('showWind').checked;

    if(showRainCk) {{
        rainZones.forEach(function(z) {{
            var xy = latLonToXY(z.lat, z.lon);
            var pulse = Math.sin(t*0.05)*0.12;
            var r = (80 + z.intensity*60)*(1+pulse);
            var grd = ctx.createRadialGradient(xy.x,xy.y,0,xy.x,xy.y,r);
            grd.addColorStop(0,'rgba(41,128,185,'+(z.intensity*0.18)+')');
            grd.addColorStop(0.5,'rgba(41,128,185,'+(z.intensity*0.07)+')');
            grd.addColorStop(1,'rgba(0,0,0,0)');
            ctx.beginPath(); ctx.arc(xy.x,xy.y,r,0,Math.PI*2);
            ctx.fillStyle=grd; ctx.fill();
        }});
        var u0=windU(cvs.width/2,cvs.height/2,t);
        var v0=windV(cvs.width/2,cvs.height/2,t);
        var rainAngle=Math.atan2(u0, Math.abs(v0)*2);
        drops.forEach(function(d) {{
            ctx.strokeStyle='rgba(100,181,246,'+d.alpha+')';
            ctx.lineWidth=0.9;
            ctx.beginPath(); ctx.moveTo(d.x,d.y);
            ctx.lineTo(d.x+Math.sin(rainAngle)*d.len, d.y+Math.cos(rainAngle)*d.len);
            ctx.stroke();
            d.x+=windU(d.x,d.y,t)*0.5; d.y+=d.speed;
            if(d.y > cvs.height+10) {{
                var angle=Math.random()*Math.PI*2;
                var dist=Math.random()*d.radius;
                var cxy=latLonToXY(d.zone.lat,d.zone.lon);
                d.x=cxy.x+Math.cos(angle)*dist; d.y=-10;
            }}
        }});
    }}

    if(showWindCk) {{
        windParticles.forEach(function(p) {{
            var u=windU(p.x,p.y,t), v=windV(p.x,p.y,t);
            var spd=Math.sqrt(u*u+v*v);
            var fadeIn=Math.min(p.age/15,1);
            var fadeOut=Math.max(0,1-(p.age-p.maxAge*0.6)/(p.maxAge*0.4));
            var alpha=fadeIn*fadeOut*0.45;
            ctx.strokeStyle='rgba('+(80+Math.round(spd*40))+','+(140+Math.round(spd*30))+',220,'+alpha.toFixed(2)+')';
            ctx.lineWidth=0.8+spd*0.2;
            ctx.beginPath(); ctx.moveTo(p.x,p.y);
            p.x+=u; p.y+=v; p.age++;
            ctx.lineTo(p.x,p.y); ctx.stroke();
            if(p.age>p.maxAge||p.x<0||p.x>cvs.width||p.y<0||p.y>cvs.height) {{
                p.x=Math.random()*cvs.width; p.y=Math.random()*cvs.height;
                p.age=0; p.maxAge=60+Math.floor(Math.random()*50);
            }}
        }});
    }}
    t++;
    requestAnimationFrame(drawWeather);
}}
drawWeather();

// ── 지도 내 미니 정보 패널 (클릭 시 즉시 표시) ──
// → 분할 화면: 지도 오른쪽 고정 패널(HTML·CSS에 미리 배치 → 지도 크기 계산이 처음부터 맞음). 선택 없으면 김포↔제주 비행 중 목록
// → 패널을 위(목록 #flightList) / 아래(상세 #flightDetail)로 나눔
var listEl = document.getElementById('flightList');
var detailEl = document.getElementById('flightDetail');

// 선택 없을 때: 지금 떠 있는 김포↔제주 편 목록 (예정 도착순), 줄 클릭 → 그 비행기 선택
// → 항상 위쪽에 표시, 최대 10편, 선택된 편은 강조
function showFlightList() {{
    var showMl = document.getElementById('showMl').checked;
    var list = flightsData.filter(function(f) {{
        var g = f.gw;
        return g && !f.on_ground &&
            ((g.depCode === 'GMP' && g.arrCode === 'CJU') || (g.depCode === 'CJU' && g.arrCode === 'GMP'));
    }}).sort(function(a, b) {{ return (a.gw.arrPlan || '').localeCompare(b.gw.arrPlan || ''); }});
    var total = list.length;
    list = list.slice(0, 10);

    var th = "padding:6px 4px;font-size:11px;color:#78909c;font-weight:600;border-bottom:1px solid #e0e0e0;text-align:center;position:sticky;top:0;background:#fff;";
    var td = "padding:8px 4px;font-size:13px;text-align:center;border-bottom:1px solid #f0f0f0;";
    var html = "<div style='background:#1565c0;padding:10px 16px;'>";
    html += "<div style='font-size:15px;font-weight:900;color:#fff;'>김포↔제주 비행 중 (" + total + "편" + (total > 10 ? ", 도착 빠른 10편" : "") + ")</div>";
    html += "<div style='font-size:11px;color:rgba(255,255,255,0.85);margin-top:2px;'>지도에서 비행기를 누르거나 아래 줄을 선택하세요</div></div>";
    if(list.length === 0) {{
        html += "<div style='text-align:center;padding:18px 14px;color:#78909c;font-size:13px;'>지금 비행 중인 김포↔제주 편이 없어요</div>";
    }} else {{
        html += "<div class='list-scroll'><table style='width:100%;border-collapse:collapse;'>";
        html += "<tr><th style='" + th + "width:26px;'></th><th style='" + th + "'>편명</th><th style='" + th + "'>구간</th><th style='" + th + "'>예정 도착</th>" +
                (showMl ? "<th style='" + th + "color:#e65100;'>ML 예측</th>" : "") + "</tr>";
        list.forEach(function(f) {{
            var g = f.gw;
            html += "<tr class='sw-row' title='" + esc(f.callsign) + "' onclick='window._selectFlight(this)'" +
                    (f.callsign === selectedCallsign ? " style='background:#e3f2fd;'" : "") + ">";
            // 라디오 버튼: 표시용(클릭은 줄 전체가 받음)
            html += "<td style='" + td + "padding:8px 0 8px 8px;'><input type='radio' name='swsel' style='accent-color:#1565c0;pointer-events:none;margin:0;'" +
                    (f.callsign === selectedCallsign ? " checked" : "") + "></td>";
            html += "<td style='" + td + "font-weight:700;color:#1565c0;'>" + esc(f.flightNo || f.callsign) + "</td>";
            html += "<td style='" + td + "font-size:12px;color:#546e7a;'>" + (g.depCode === 'GMP' ? "김포→제주" : "제주→김포") + "</td>";
            html += "<td style='" + td + "'>" + (fmtTime(g.arrEst || g.arrPlan) || "—") + "</td>";
            if(showMl) html += "<td style='" + td + "color:#e65100;font-weight:700;'>" + (f.ml ? fmtTime(f.ml.eta) : "—") + "</td>";
            html += "</tr>";
        }});
        html += "</table></div>";
    }}
    var sc = listEl.querySelector('.list-scroll');
    var keepTop = sc ? sc.scrollTop : 0;   // 다시 그려도 목록 스크롤 위치 유지
    listEl.innerHTML = html;
    sc = listEl.querySelector('.list-scroll');
    if(sc) sc.scrollTop = keepTop;
    return list.length ? list[0].callsign : '';   // 맨 위 편 (자동 선택용)
}}

// 패널 다시 그리기: 선택된 비행기가 있으면 상세, 없으면(또는 사라졌으면) 목록
// → 목록은 항상 위에, 아래는 선택한 비행기 상세 또는 안내
function refreshSidePanel() {{
    var fd = selectedCallsign && flightsData.find(function(f) {{ return f.callsign === selectedCallsign; }});
    if(!fd) selectedCallsign = '';
    var top = showFlightList();
    // 선택이 없으면(처음 열 때, 선택한 편이 착륙해 사라졌을 때) 목록 맨 위 편을 자동 선택 → 검색까지 실행
    if(!fd && top) {{ selectFlight(top); return; }}
    if(fd) showInfoPanel(fd);
    else detailEl.innerHTML = "<div style='text-align:center;padding:40px 20px;color:#90a4ae;font-size:13px;line-height:1.7;'>" +
        "✈️<br>지도에서 비행기나 위 목록의 편을 선택하면<br>운항 정보와 ML 예측이 여기에 표시돼요</div>";
}}

function fmtTime(t) {{
    // "20250504083000" → "08:30"
    if(!t || t.length < 12) return '';
    return t.substr(8,2) + ':' + t.substr(10,2);
}}

function squawkBadge(sq) {{
    if(!sq) return '';
    var color = '#555', label = sq;
    if(sq==='7700') {{ color='#c62828'; label='7700 긴급'; }}
    else if(sq==='7600') {{ color='#e65100'; label='7600 통신불능'; }}
    else if(sq==='7500') {{ color='#ad1457'; label='7500 하이재킹'; }}
    return '<span style="background:'+color+';color:#fff;font-size:9px;padding:2px 6px;border-radius:4px;margin-left:4px;">SQWK '+label+'</span>';
}}

function esc(s) {{
    return String(s == null ? "" : s).replace(/[&<>"']/g, function(c) {{
        return {{'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}}[c];
    }});
}}

// 공항공사 운항정보 형식: 편명·항공사 / 출발 ✈ 도착 / 계획·변경시각 표 / 속도·고도 (로고·사진 없음)
function showInfoPanel(f) {{
    var showGw = document.getElementById('showGw').checked;
    var g = showGw ? f.gw : null;
    var no = f.flightNo || f.callsign || "미확인";
    var al = airlineMap[no.substring(0, 2)] || {{name:'', color:'#1565c0'}};
    var airline = (g && g.airline) || al.name || "";
    var altFt  = Math.round((f.altitude || 0) * 3.28084);
    var spdKts = Math.round((f.speed || 0) / 1.852);

    var html = "";
    // 헤더 한 줄: 편명 [항공사] (높이 축소)
    html += "<div style='background:" + al.color + ";padding:8px 14px;'>";
    html += "<span style='font-size:17px;font-weight:900;color:#fff;letter-spacing:1px;'>" + esc(no) + "</span>";
    if(airline) html += "<span style='font-size:13px;color:rgba(255,255,255,0.9);margin-left:6px;'>[" + esc(airline) + "]</span>";
    html += "</div>";  // ✕(선택 해제) 제거: 라디오 방식이라 항상 한 편 선택
    html += "<div style='padding:14px 16px;'>";

    if(g) {{
        var apt = function(name, code) {{
            return "<div style='text-align:center;flex:1;'><div style='font-size:22px;font-weight:900;color:#1565c0;'>" + esc(name || code || "—") + "</div>" +
                   "<div style='font-size:11px;color:#78909c;margin-top:2px;'>" + esc(code) + "</div></div>";
        }};
        html += "<div style='display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;'>";
        html += apt(g.depName, g.depCode) + "<div style='font-size:26px;color:" + al.color + ";padding:0 6px;'>✈</div>" + apt(g.arrName, g.arrCode);
        html += "</div>";

        var th = "padding:5px 4px;font-size:11px;color:#78909c;font-weight:600;border-bottom:1px solid #e0e0e0;text-align:center;";
        var td = "padding:7px 4px;font-size:14px;text-align:center;border-bottom:1px solid #f0f0f0;";
        var row = function(label, plan, est, rmk) {{
            var changed = est && est !== plan;
            return "<tr><td style='" + td + "font-size:12px;color:#546e7a;font-weight:700;'>" + label + "</td>" +
                   "<td style='" + td + "'>" + (fmtTime(plan) || "—") + "</td>" +
                   "<td style='" + td + "color:" + (changed ? "#d84315" : "#263238") + ";font-weight:" + (changed ? "700" : "400") + ";'>" + (fmtTime(est) || "—") + "</td>" +
                   "<td style='" + td + "font-size:12px;color:#1565c0;'>" + esc(rmk || "—") + "</td></tr>";
        }};
        html += "<table style='width:100%;border-collapse:collapse;margin-bottom:12px;'>";
        html += "<tr><th style='" + th + "'></th><th style='" + th + "'>계획시각</th><th style='" + th + "'>변경시각</th><th style='" + th + "'>현황</th></tr>";
        html += row("출발", g.depPlan, g.depEst, g.depRmk) + row("도착", g.arrPlan, g.arrEst, g.arrRmk);
        html += "</table>";
        var m = document.getElementById('showMl').checked ? f.ml : null;
        if(m) {{
            // 표 형식: 구분 | SkyWatch ETA | 머신러닝 ETA(선형회귀·랜덤포레스트·XGBoost) | 공공데이터 ETA, 가장 이른 모델(pick) 주황 강조
            // → 세로형: 행 = 방식(SkyWatch / 머신러닝 세 모델 / 공공데이터), 열 = 방식 | 계산 시점 | 예상 도착
            var models = m.models || [];
            var nowKst = new Date(Date.now() + 9 * 3600000).toISOString().substr(11, 5);   // 현재 시각(KST)
            var vth = "padding:6px 8px;font-size:12px;color:#8d6e63;font-weight:600;border-bottom:1px solid #f1dcc3;";
            var vtd = "padding:8px 8px;font-size:13px;color:#455a64;border-bottom:1px solid #f6e7d6;";
            var hot = "color:#e65100;font-weight:700;";
            var sub = function(t) {{ return " <span style='font-size:11px;color:#90a4ae;font-weight:400;'>" + t + "</span>"; }};
            var vrow = function(name, basis, eta, bg, extra) {{
                return "<tr style='background:" + (bg || "transparent") + ";'>" +
                       "<td style='" + vtd + (extra || "") + "'>" + name + "</td>" +
                       "<td style='" + vtd + "text-align:center;" + (extra || "") + "'>" + basis + "</td>" +
                       "<td style='" + vtd + "text-align:center;" + (extra || "") + "'>" + eta + "</td></tr>";
            }};

            html += "<div style='background:#fff4e5;border-radius:8px;padding:10px;margin-bottom:12px;'>";
            html += "<div style='font-size:17px;font-weight:700;color:#e65100;'>ML 예측 도착 " + fmtTime(m.eta) +
                    " <span style='font-size:11px;font-weight:400;color:#8d6e63;'>(" + esc(m.pick) + " · 검증 평균 오차 " + m.mae + "분)</span></div>";
            html += "<table style='width:100%;table-layout:fixed;border-collapse:collapse;margin-top:8px;word-break:keep-all;'>";
            html += "<tr><th style='" + vth + "text-align:left;width:46%;'>방식</th><th style='" + vth + "text-align:center;'>계산 시점</th>" +
                    "<th style='" + vth + "text-align:center;'>예상 도착</th></tr>";
            html += vrow("SkyWatch" + sub("거리÷속도"), nowKst, f.swEta ? esc(f.swEta) : "–");
            // '머신러닝 ETA' 묶음: 작은 구분 머리줄 + 연한 배경
            html += "<tr><td colspan='3' style='padding:4px 8px;font-size:11px;font-weight:600;color:#8d6e63;background:#fde6c8;'>머신러닝 ETA" +
                    sub("도착 70분 전 정보") + "</td></tr>";
            models.forEach(function(md) {{
                var isPick = md.name === m.pick;
                html += vrow((isPick ? "● " : "&nbsp;&nbsp;&nbsp;") + esc(md.name), esc(m.basis), fmtTime(md.eta), "#fffaf3", isPick ? hot : "");
            }});
            html += vrow("공공데이터" + sub("공식"), nowKst, fmtTime(g.arrEst || g.arrPlan) || "–");
            html += "</table>";
            html += "<div style='font-size:11px;color:#b0bec5;margin-top:4px;'>실제 도착·오차는 도착 후 표시</div>";
            html += "<div style='font-size:11px;color:#78909c;margin-top:6px;line-height:1.45;'>머신러닝은 도착 70분 전 정보로 계산 · 같은 항공사 앞 편 지연 " + m.prev + "분 · " +
                    (models.length >= 3 ? "세 모델 중 가장 이른 시각 선택(714편 검증 " + m.mae + "분, 예정시각 " + m.base_mae + "분)"
                                        : "선형회귀만 사용(트리 모델 파일을 읽지 못함)") +
                    (m.known_airline ? "" : " · 학습 편수가 적은 항공사") + "</div>";
            html += "<div style='font-size:11px;color:#78909c;margin-top:2px;'>연구용 시험 예측 — 공식 안내(공항·항공사)를 우선해 주세요</div>";
            html += "</div>";
        }} else if(document.getElementById('showMl').checked &&
                  !((g.depCode === 'GMP' && g.arrCode === 'CJU') || (g.depCode === 'CJU' && g.arrCode === 'GMP'))) {{
            html += "<div style='font-size:11px;color:#78909c;background:#f5f5f5;border-radius:8px;padding:8px 10px;margin-bottom:12px;'>ⓘ ML 도착 예측은 김포↔제주 노선만 제공돼요 (연구용 시험)</div>";
        }}
    }} else if(showGw) {{
        html += "<div style='text-align:center;padding:14px;margin-bottom:12px;background:#f5f5f5;border-radius:8px;color:#78909c;font-size:13px;'>운항정보 없음</div>";
    }}

    html += "<div style='font-size:13px;color:#546e7a;text-align:center;padding-top:2px;'>비행속도 <b style='color:#1565c0;'>" + spdKts.toLocaleString() + " kts</b> &nbsp;·&nbsp; 비행고도 <b style='color:#1565c0;'>" + altFt.toLocaleString() + " ft</b></div>";
    html += "</div>";

    detailEl.innerHTML = html;
}}

// ── selectFlight 확장: 패널 + ADS-B 기반 항적 ──
var _origSelectFlight = selectFlight;
selectFlight = function(callsign) {{
    // 같은 편명 재클릭 시에도 패널 다시 열기
    _origSelectFlight(callsign);
    var fd = flightsData.find(function(f) {{ return f.callsign === callsign; }});
    if(!fd) return;

    // 팝업: Python에서 붙인 공항공사 GW 운항정보(fd.gw) 사용
    // → 목록 강조도 함께 갱신되도록 패널 전체 다시 그림
    refreshSidePanel();

}};
refreshSidePanel();  // 처음엔 김포↔제주 비행 중 목록 + 선택 안내
</script>
</body>
</html>
"""
# 깜박임 방지: 지도 iframe은 경로선·날씨 표시가 바뀔 때만 새로 만듦
# → 경로선(routeData)은 지도 JS에서 실제로 그리지 않아 제외: 검색할 때마다 지도가 다시 만들어지는 것 방지
_map_key = (show_weather,)
if st.session_state.get("_map_key") != _map_key:
    st.session_state["_map_key"] = _map_key
    st.session_state["_map_html"] = map_html
st.components.v1.html(st.session_state["_map_html"], height=760, scrolling=False)  # 실제 높이는 상단 CSS(75vh) → 760px, 같은 값 유지
# 60초마다 바뀌는 항공기·날씨·레이더는 숨은 칸으로 전달 → 지도 JS가 읽어 그 부분만 갱신
_live_json = json.dumps({"flights": flights_js, "weather": weather_js, "radar": radar_img_url}, ensure_ascii=False)
st.html(f'<div id="sw-live" style="display:none">{html.escape(_live_json)}</div>')

# ── 0 Layer: 전체 항공기 현황 ── → 상단 제목줄로 이동(카드 영역 삭제, 평균 고도·속도 제외)
# st.markdown("---")  # 지도와 편명 검색 사이 빈 공간 줄이려고 구분선 제거

# ai_analysis_panel()  # 지도 아래 배치 → 당분간 OFF (다시 켜려면 주석 해제 + 아래 배지 bool(ANTHROPIC_API_KEY)로 복구)

# ── 지도 클릭 → 편명 자동 입력 처리 ──
url_flight = st.query_params.get("flight", "")
if url_flight and url_flight != st.session_state.get("_last_searched", ""):
    st.session_state.callsign_input = url_flight
    st.session_state["_auto_search"] = url_flight  # 자동검색 트리거

# st.markdown("---")  # 편명 검색을 지도 바로 아래로 붙이려고 구분선 제거

# ── 하단 4칸: @st.fragment로 분리 → 검색 시 지도 영역 재렌더링 없음 ──
@st.fragment
def bottom_panel():
    # flights 데이터는 fragment 안에서도 session_state 경유로 접근
    flights = st.session_state.get("_flights_cache", [])

    # ── 지도 클릭 자동 감지 ──
    _auto = st.session_state.pop("_auto_search", None)
    if _auto and _auto != st.session_state.get("_last_searched", ""):
        st.session_state.callsign_input = _auto

    col_l, col_ml, col_mr, col_r = st.columns([1.2, 1.8, 1.8, 1.5])

    with col_l:
        st.markdown('<div class="section-title">🔍 편명 검색</div>', unsafe_allow_html=True)
        st.markdown('<div class="click-hint">💡 지도나 오른쪽 목록에서 항공기를 선택하면 자동으로 검색돼요</div>', unsafe_allow_html=True)

        # form: 검색 버튼(또는 엔터)을 눌러야만 실행 — 지도 클릭으로 입력창 포커스가 빠져도 자동 검색 안 됨
        with st.form("search_form", border=False):
            callsign_input = st.text_input(
                "편명 입력",
                placeholder="✈️ 편명 입력 (예: KAL017, AAR101)",
                value=st.session_state.callsign_input,
                key="callsign_text",
                label_visibility="collapsed"
            )
            search_btn = st.form_submit_button("🔍 검색", use_container_width=True)

        # 버튼 클릭 OR 지도 클릭 자동검색 OR 엔터
        auto_triggered = (_auto is not None)
        do_search = search_btn or auto_triggered or (
            callsign_input and
            callsign_input != st.session_state.get("_last_searched", "")
        )

        if do_search and callsign_input:
            st.session_state["_last_searched"] = callsign_input
            with st.spinner("검색 중..."):
                _fl = st.session_state.get("_flights_cache", [])
                # IATA("KE1059")/ICAO("KAL1059") 어느 쪽으로 입력해도 매칭되도록 후보 콜사인 확장
                _search_candidates = set(candidate_callsigns(callsign_input)) | {callsign_input.strip().upper()}
                current_flight = next(
                    (f for f in _fl if f[1] and f[1].strip().upper() in _search_candidates),
                    None
                )
                if current_flight:
                    alt = current_flight[7] or 0
                    spd = (current_flight[9] or 0) * 3.6
                    hdg = current_flight[10] or 0
                    cty = current_flight[2] or "알 수 없음"
                    desc = current_flight[11] if len(current_flight) > 11 else ""
                    cur_lat, cur_lon = current_flight[6], current_flight[5]

                    st.markdown(f"""
                    <div class="result-card">
                        <div class="result-title">✈️ {callsign_input.upper()} {("— "+desc) if desc else ""}</div>
                        <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-top:8px;">
                            <div style="background:#0a1628;border-radius:6px;padding:8px;text-align:center;">
                                <div style="font-size:1.1rem;font-weight:700;color:#4fc3f7;">{alt:.0f}m</div>
                                <div style="font-size:0.7rem;color:#4a6080;">고도</div>
                            </div>
                            <div style="background:#0a1628;border-radius:6px;padding:8px;text-align:center;">
                                <div style="font-size:1.1rem;font-weight:700;color:#4fc3f7;">{spd:.0f}km/h</div>
                                <div style="font-size:0.7rem;color:#4a6080;">속도</div>
                            </div>
                            <div style="background:#0a1628;border-radius:6px;padding:8px;text-align:center;">
                                <div style="font-size:1.1rem;font-weight:700;color:#ffa726;">{hdg:.0f}°</div>
                                <div style="font-size:0.7rem;color:#4a6080;">방향</div>
                            </div>
                            <div style="background:#0a1628;border-radius:6px;padding:8px;text-align:center;">
                                <div style="font-size:1.0rem;font-weight:700;color:#76c442;">{cty}</div>
                                <div style="font-size:0.7rem;color:#4a6080;">등록국</div>
                            </div>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

                    # 공항 근접 체크
                    nearest = min(AIRPORTS, key=lambda a: dist_km(cur_lat, cur_lon, a["lat"], a["lon"]))
                    d_near = dist_km(cur_lat, cur_lon, nearest["lat"], nearest["lon"])
                    if d_near < 80 and alt < 5000:
                        st.markdown(f"""
                        <div class="arrival-alert">
                            🛬 <b style="color:#76c442">{nearest["name"]} ({nearest["iata"]}) 근접!</b><br>
                            <span style="font-size:0.8rem;color:#b8e986;">거리 {d_near:.0f}km | 고도 {alt:.0f}m</span>
                        </div>
                        """, unsafe_allow_html=True)
                    st.session_state.show_3d_flight = current_flight
                else:
                    st.warning(f"현재 상공에서 **{callsign_input.upper()}** 를 찾을 수 없어요.")
                    st.session_state.show_3d_flight = None
                    current_flight = None
                    cur_lat = cur_lon = None

                # 국내선 운항 정보 (공공API)
                domestic = search_flight_info(callsign_input)
                found_dep = None
                found_dest = None
                sched_dep_t = ""
                sched_arr_t = ""

                if domestic:
                    item = domestic[0]
                    dep_nm  = item.get("depAirportNm", "")
                    arr_nm  = item.get("arrAirportNm", "")
                    dep_t   = str(item.get("depPlandTime", ""))
                    arr_t   = str(item.get("arrPlandTime", ""))
                    airline = item.get("airlineNm", "")
                    sched_dep_t = f"{dep_t[8:10]}:{dep_t[10:12]}" if len(dep_t) >= 12 else dep_t
                    sched_arr_t = f"{arr_t[8:10]}:{arr_t[10:12]}" if len(arr_t) >= 12 else arr_t

                    st.markdown(f"""
                    <div class="result-card" style="margin-top:6px;">
                        <div class="result-title">🛫 국내선 운항정보</div>
                        <div style="font-size:0.78rem;color:#7ab3d4;margin:4px 0 8px 0;">{airline}</div>
                        <div style="display:flex;align-items:center;justify-content:space-between;
                                    background:#0a1628;border-radius:8px;padding:10px;">
                            <div style="text-align:center;">
                                <div style="font-size:1.0rem;font-weight:700;color:#4fc3f7;">{dep_nm[:3] if dep_nm else "—"}</div>
                                <div style="font-size:0.7rem;color:#4a6080;">{sched_dep_t}</div>
                            </div>
                            <div style="color:#4a6080;font-size:1.2rem;">→</div>
                            <div style="text-align:center;">
                                <div style="font-size:1.0rem;font-weight:700;color:#ffa726;">{arr_nm[:3] if arr_nm else "—"}</div>
                                <div style="font-size:0.7rem;color:#4a6080;">{sched_arr_t}</div>
                            </div>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

                    for a in AIRPORTS:
                        if dep_nm and (a["keyword"] in dep_nm or dep_nm in a["name"]):
                            found_dep = a
                        if arr_nm and (a["keyword"] in arr_nm or arr_nm in a["name"]):
                            found_dest = a

                # fallback: 방향+위치로 목적지 추론
                if not found_dest and current_flight:
                    lat, lon = current_flight[6], current_flight[5]
                    hdg = current_flight[10] or 0
                    candidates = []
                    for a in AIRPORTS:
                        d = dist_km(lat, lon, a["lat"], a["lon"])
                        if d < 5: continue
                        dy = a["lat"] - lat
                        dx = a["lon"] - lon
                        angle_to = (math.degrees(math.atan2(dx, dy)) + 360) % 360
                        angle_diff = abs(((angle_to - hdg + 180) % 360) - 180)
                        candidates.append((angle_diff, d, a))
                    if candidates:
                        candidates.sort(key=lambda x: x[0] * 0.5 + x[1] * 0.1)
                        best_angle, best_dist, best_airport = candidates[0]
                        if best_angle < 90:
                            found_dest = best_airport
                            st.markdown(f"""
                            <div class="result-card" style="border-color:#1565c0;">
                                <div style="font-size:0.78rem;color:#7ab3d4;">📡 추정 목적지 (방향 분석)</div>
                                <b style="color:#4fc3f7">→ {best_airport["name"]} ({best_airport["iata"]})</b>
                                <div style="font-size:0.75rem;color:#888;">{best_dist:.0f}km | 편차 {best_angle:.0f}°</div>
                            </div>
                            """, unsafe_allow_html=True)

                # tracked_flight_info 저장 (지도 경로선용)
                tracked = {}
                if current_flight:
                    tracked["cur_lat"] = current_flight[6]
                    tracked["cur_lon"] = current_flight[5]
                if found_dep:
                    tracked["dep_lat"] = found_dep["lat"]
                    tracked["dep_lon"] = found_dep["lon"]
                    tracked["dep_name"] = found_dep["name"]
                if found_dest:
                    tracked["arr_lat"] = found_dest["lat"]
                    tracked["arr_lon"] = found_dest["lon"]
                    tracked["arr_name"] = found_dest["name"]
                st.session_state.tracked_flight_info = tracked
                st.session_state.dest_airport = found_dest
                st.session_state.dep_airport  = found_dep
                st.session_state.current_flight = current_flight
                st.session_state.flight_spd = (current_flight[9] or 0) * 3.6 if current_flight else 0

                # ── AI 분석용 데이터 저장 ──
                spd_kmh = (current_flight[9] or 0) * 3.6 if current_flight else 0
                prog_ai = None
                if current_flight and found_dep and found_dest:
                    prog_ai = calc_flight_progress(
                        current_flight[6], current_flight[5],
                        found_dep, found_dest, spd_kmh
                    )
                st.session_state["searched_callsign"] = callsign_input
                st.session_state["ai_callsign"] = current_flight[1] if current_flight else callsign_input
                st.session_state["ai_dep"]   = found_dep["name"]  if found_dep  else "알 수 없음"
                st.session_state["ai_arr"]   = found_dest["name"] if found_dest else "알 수 없음"
                st.session_state["ai_alt"]   = current_flight[7]  if current_flight else "알 수 없음"
                st.session_state["ai_speed"] = round(spd_kmh)     if spd_kmh else "알 수 없음"
                st.session_state["ai_eta"]   = prog_ai["eta_time"] if prog_ai and prog_ai.get("eta_time") else "계산 중"
                if found_dest:
                    st.session_state["ai_weather"] = get_airport_weather(found_dest["nx"], found_dest["ny"])
                    st.session_state["ai_delays"]  = get_airport_delays(found_dest["keyword"])
                else:
                    st.session_state["ai_weather"] = {}
                    st.session_state["ai_delays"]  = []

    dest_airport   = st.session_state.get("dest_airport")
    dep_airport    = st.session_state.get("dep_airport")
    current_flight = st.session_state.get("current_flight")
    flight_spd     = st.session_state.get("flight_spd", 0)

    # ── col_ml: 비행 진행률 + ETA + 지연결항 ──
    with col_ml:
        st.markdown('<div class="section-title">📊 비행 진행률</div>', unsafe_allow_html=True)
        if current_flight and dest_airport:
            cur_lat = current_flight[6]
            cur_lon = current_flight[5]
            eff_dep = dep_airport
            if not eff_dep:
                eff_dep = max(AIRPORTS, key=lambda a: dist_km(cur_lat, cur_lon, a["lat"], a["lon"]))
            if eff_dep and eff_dep["iata"] == dest_airport["iata"]:
                eff_dep = None
            prog = calc_flight_progress(cur_lat, cur_lon, eff_dep, dest_airport, flight_spd)
            if prog:
                pct       = prog["progress"]
                eta_min   = prog["eta_min"]
                eta_time  = prog["eta_time"]
                remain_km = prog["remain_km"]
                total_km  = prog["total_km"]
                dep_label = eff_dep["iata"] if eff_dep else "출발"
                arr_label = dest_airport["iata"]

                # ── 진행률 + ETA 통합 카드 ──
                alert_html = ""
                if eta_min is not None and eta_min <= 20:
                    alert_html = f'<div style="margin-top:8px;padding:8px 10px;background:#0d2200;border-radius:8px;border-left:3px solid #76c442;font-size:0.82rem;color:#b8e986;">🔔 <b>도착 임박!</b> {dest_airport["name"]}까지 약 <b>{eta_min}분</b></div>'
                elif eta_min is not None and eta_min <= 45:
                    alert_html = f'<div style="margin-top:8px;padding:8px 10px;background:#2d1800;border-radius:8px;border-left:3px solid #ffa726;font-size:0.82rem;color:#ffe0b2;">⏰ <b>곧 도착</b> — 약 {eta_min}분 후 예정</div>'

                st.markdown(f"""
                <div class="result-card" style="padding:14px;">
                    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                        <div style="text-align:center;">
                            <div style="font-size:0.95rem;font-weight:700;color:#4fc3f7;">🛫 {dep_label}</div>
                        </div>
                        <div style="text-align:center;">
                            <div style="font-size:1.5rem;font-weight:900;color:#e0e6f0;">{pct:.0f}%</div>
                            <div style="font-size:0.68rem;color:#4a6080;">진행률</div>
                        </div>
                        <div style="text-align:center;">
                            <div style="font-size:0.95rem;font-weight:700;color:#ffa726;">🛬 {arr_label}</div>
                        </div>
                    </div>
                    <div class="progress-bar-wrap">
                        <div class="progress-bar-fill" style="width:{pct}%;">
                            <span style="position:absolute;right:-10px;top:50%;transform:translateY(-50%);font-size:14px;">✈️</span>
                        </div>
                    </div>
                    <div style="display:flex;justify-content:space-between;font-size:0.7rem;color:#4a6080;margin-top:4px;">
                        <span>총 {total_km}km</span><span>남은 {remain_km}km</span>
                    </div>
                    <div style="display:flex;justify-content:space-between;align-items:center;
                                background:#0a1628;border-radius:8px;padding:10px 14px;margin-top:10px;">
                        <div>
                            <div style="font-size:0.7rem;color:#4a6080;">예상 도착 (KST)</div>
                            <div style="font-size:1.5rem;font-weight:700;color:#4fc3f7;">🕐 {eta_time if eta_time else "—"}</div>
                        </div>
                        <div style="text-align:right;">
                            <div style="font-size:0.7rem;color:#4a6080;">남은 시간</div>
                            <div style="font-size:1.2rem;font-weight:700;color:#ffa726;">{str(eta_min)+"분" if eta_min else "—"}</div>
                        </div>
                    </div>
                    {alert_html}
                </div>
                """, unsafe_allow_html=True)
            else:
                st.markdown('<div class="alert-banner" style="border-color:#4a6080;color:#7ab3d4;">경로 계산 중...</div>', unsafe_allow_html=True)
        else:
            st.markdown('<div class="alert-banner" style="border-color:#4a6080;color:#7ab3d4;padding:30px;text-align:center;">✈️ 편명 검색 후<br>진행률이 표시됩니다</div>', unsafe_allow_html=True)

        # ── 지연·결항 ──
        if dest_airport:
            st.markdown('<div class="section-title" style="margin-top:12px;">🚨 지연·결항</div>', unsafe_allow_html=True)
            airport_delays = get_airport_delays(dest_airport["keyword"])
            if airport_delays:
                for d in airport_delays[:3]:
                    sched = str(d["sched"])
                    sched_fmt = f"{sched[8:10]}:{sched[10:12]}" if len(sched) >= 12 else sched
                    is_cancel = any(kw in str(d["remark"]) for kw in ["결항","Cancel","취소"])
                    card_color = "#c0392b" if is_cancel else "#e67e22"
                    status_icon = "🚫 결항" if is_cancel else "🕐 지연"
                    st.markdown(f"""
                    <div style="display:flex;justify-content:space-between;align-items:center;
                                background:#0a1628;border-radius:8px;padding:8px 12px;margin:3px 0;
                                border-left:3px solid {card_color};">
                        <div>
                            <span style="color:{card_color};font-weight:700;font-size:0.8rem;">{status_icon}</span>
                            &nbsp;<b style="color:#e0e6f0;font-size:0.85rem;">{d["flight_id"]}</b>
                            <span style="color:#7ab3d4;font-size:0.75rem;"> {d["airline"]}</span>
                        </div>
                        <div style="font-size:0.72rem;color:#888;">{sched_fmt}</div>
                    </div>
                    """, unsafe_allow_html=True)
            else:
                st.markdown('<div style="background:#0a1628;border-radius:8px;padding:10px 14px;border-left:3px solid #27ae60;font-size:0.82rem;color:#7ecba1;">✅ 지연·결항 없음</div>', unsafe_allow_html=True)

    # ── col_mr: 목적지 날씨 + 시간대별 예보 ──
    with col_mr:
        if dest_airport:
            st.markdown(f'<div class="section-title">🌤️ {dest_airport["name"]} 날씨</div>', unsafe_allow_html=True)
            apt_weather = get_airport_weather(dest_airport["nx"], dest_airport["ny"])
            if apt_weather and apt_weather["temp"] is not None:
                w       = apt_weather
                sky_i   = sky_icon(w.get("sky"), w.get("rain"), w.get("wind_speed"))
                w_arrow = wind_arrow(w["wind_dir"])
                rain_val = w["rain"] or 0
                rain_html = f'<div style="padding:6px 10px;background:#2d1800;border-radius:6px;color:#ffa726;font-size:0.8rem;">⚠️ 강수 {rain_val}mm</div>' if rain_val > 0 else '<div style="padding:6px 10px;background:#0d2200;border-radius:6px;color:#76c442;font-size:0.8rem;">✅ 맑음 · 강수 없음</div>'
                st.markdown(f"""
                <div class="result-card" style="padding:14px;">
                    <div style="display:flex;align-items:center;gap:14px;margin-bottom:10px;">
                        <div style="font-size:3rem;line-height:1;">{sky_i}</div>
                        <div style="flex:1;">
                            <div style="font-size:2rem;font-weight:700;color:#4fc3f7;line-height:1;">{w["temp"]}°C</div>
                            <div style="font-size:0.72rem;color:#7ab3d4;margin-top:4px;">
                                💧 습도 {w["humidity"] or 0}%
                                &nbsp;|&nbsp;
                                💨 {w_arrow} {w["wind_speed"] or 0}m/s
                            </div>
                        </div>
                    </div>
                    {rain_html}
                </div>
                """, unsafe_allow_html=True)

            st.markdown('<div style="font-size:0.78rem;color:#4fc3f7;margin:8px 0 4px 0;font-weight:600;">⏱️ 시간대별 예보</div>', unsafe_allow_html=True)
            forecasts = get_weather_forecast(dest_airport["nx"], dest_airport["ny"])
            if forecasts:
                cells = ""
                for fc in forecasts:
                    t = fc.get("time", "")
                    t_fmt = (t[:2] + ":" + t[2:]) if len(t) == 4 else t
                    icon  = forecast_sky_icon(fc.get("pty", 0), fc.get("sky"))
                    temp  = fc.get("temp", "—")
                    rain  = fc.get("rain", 0) or 0
                    rain_str = ('<div style="font-size:0.6rem;color:#64b5f6;">' + str(rain) + "mm</div>") if rain > 0 else ""
                    cells += (
                        '<div class="forecast-cell">'
                        + '<div class="fc-time">' + str(t_fmt) + "</div>"
                        + '<div class="fc-icon">' + str(icon) + "</div>"
                        + '<div class="fc-temp">' + str(temp) + "°</div>"
                        + rain_str + "</div>"
                    )
                st.markdown('<div class="forecast-row">' + cells + "</div>", unsafe_allow_html=True)
            else:
                st.markdown('<div style="font-size:0.78rem;color:#4a6080;">예보 데이터 없음</div>', unsafe_allow_html=True)
        else:
            st.markdown('<div class="section-title">🌤️ 목적지 날씨</div>', unsafe_allow_html=True)
            st.markdown('<div class="alert-banner" style="border-color:#4a6080;color:#7ab3d4;padding:30px;text-align:center;">✈️ 편명 검색 후<br>목적지 날씨가 표시됩니다</div>', unsafe_allow_html=True)

    # ── col_r: 공항 정보 + 도착 안내 ──
    with col_r:
        st.markdown('<div class="section-title">🏢 공항 안내</div>', unsafe_allow_html=True)
        if dest_airport:
            iata = dest_airport["iata"]
            terminal_info = {
                "ICN": "T1 (동편·서편) / 탑승동 / T2",
                "GMP": "국내선터미널 / 국제선터미널",
                "CJU": "단일터미널",
                "PUS": "국내선 / 국제선",
                "TAE": "단일터미널",
            }.get(iata, "단일터미널")

            st.markdown(f"""
            <div class="result-card">
                <div class="result-title">🏢 {dest_airport["name"]}</div>
                <div style="font-size:0.82rem;color:#b0c4d8;line-height:1.8;">
                    📍 IATA: <b style="color:#4fc3f7">{iata}</b><br>
                    🏗️ 터미널: {terminal_info}<br>
                    📡 실시간 게이트: 공항 FIDS 확인
                </div>
            </div>
            """, unsafe_allow_html=True)

            # 도착 안내 체크리스트
            eta_min = None
            if current_flight and dest_airport and dep_airport:
                prog = calc_flight_progress(
                    current_flight[6], current_flight[5],
                    dep_airport, dest_airport, flight_spd
                )
                if prog: eta_min = prog["eta_min"]

            if eta_min is not None:
                checklist = []
                if eta_min > 60:
                    checklist = [("✅","비행 중 (순항)"),("⬜","착륙 준비"),("⬜","수하물 수취"),("⬜","입국심사")]
                elif eta_min > 20:
                    checklist = [("✅","비행 중 (순항)"),("🔄","착륙 준비 중"),("⬜","수하물 수취"),("⬜","입국심사")]
                else:
                    checklist = [("✅","비행 중"),("✅","착륙 임박"),("🔄","수하물 수취 예정"),("⬜","입국심사")]

                st.markdown('<div style="font-size:0.8rem;color:#4fc3f7;margin:10px 0 4px 0;">📋 도착 단계</div>', unsafe_allow_html=True)
                items_html = "".join(
                    f'<div style="font-size:0.82rem;color:#b0c4d8;padding:3px 0;">{icon} {label}</div>'
                    for icon, label in checklist
                )
                st.markdown(f'<div class="result-card" style="padding:12px;">{items_html}</div>', unsafe_allow_html=True)
        else:
            st.markdown('<div class="alert-banner" style="border-color:#4a6080;color:#7ab3d4;">✈️ 편명 검색하면 공항 안내가 표시돼요</div>', unsafe_allow_html=True)

# ── fragment 종료 + 호출 ──
bottom_panel()

# ── FIDS 전광판 (전체 가로) ──
@st.fragment
def fids_panel():
    st.markdown("---")
    st.markdown('''
    <div style="display:flex;align-items:center;gap:12px;margin-bottom:10px;">
        <div style="font-size:1.1rem;font-weight:700;color:#4fc3f7;letter-spacing:2px;">📺 실시간 공항 출도착 현황 (FIDS)</div>
        <div style="font-size:0.75rem;color:#4a6080;background:#0a1628;padding:3px 10px;border-radius:10px;border:1px solid #1a3a5c;">
            편명 검색 시 해당 공항 기준 표시
        </div>
    </div>
    ''', unsafe_allow_html=True)

    dest_airport = st.session_state.get("dest_airport")
    airport_kw   = dest_airport["keyword"] if dest_airport else ""
    airport_nm   = dest_airport["name"]    if dest_airport else "전체"

    fids_col1, fids_col2 = st.columns(2)

    for col, direction in [(fids_col1, "출발"), (fids_col2, "도착")]:
        with col:
            icon = "🛫" if direction == "출발" else "🛬"
            st.markdown(f'''
            <div style="font-size:0.88rem;font-weight:700;color:#e0e6f0;
                        background:linear-gradient(90deg,#0d2137,#1a3a5c);
                        padding:8px 14px;border-radius:8px;margin-bottom:6px;
                        border-left:4px solid #4fc3f7;">
                {icon} {airport_nm} {direction} 현황
            </div>
            ''', unsafe_allow_html=True)

            flights = get_fids_flights(airport_kw)
            dir_flights = [f for f in flights if f["direction"] == direction]

            if not dir_flights:
                st.markdown('''
                <div style="text-align:center;padding:20px;color:#4a6080;
                            border:1px dashed #1a3a5c;border-radius:8px;font-size:0.82rem;">
                    🔍 편명을 검색하면 해당 공항의<br>실시간 운항 현황이 표시됩니다
                </div>
                ''', unsafe_allow_html=True)
            else:
                # 헤더
                st.markdown('''
                <div style="display:grid;grid-template-columns:1fr 1.2fr 0.8fr 1.2fr;
                            gap:4px;padding:5px 10px;
                            background:#0a1628;border-radius:6px;
                            font-size:0.72rem;color:#4a6080;font-weight:700;
                            margin-bottom:4px;">
                    <div>편명</div>
                    <div>항공사</div>
                    <div>예정</div>
                    <div>상태</div>
                </div>
                ''', unsafe_allow_html=True)

                for f in dir_flights:
                    is_cancel = f["is_cancel"]
                    is_delay  = f["is_delay"]
                    row_bg    = "#2d0a0a" if is_cancel else ("#2d1800" if is_delay else "#0a1628")
                    status_color = "#e74c3c" if is_cancel else ("#ffa726" if is_delay else "#76c442")
                    status_text  = f["status"]

                    st.markdown(f'''
                    <div style="display:grid;grid-template-columns:1fr 1.2fr 0.8fr 1.2fr;
                                gap:4px;padding:7px 10px;
                                background:{row_bg};
                                border-radius:6px;margin-bottom:3px;
                                border-left:3px solid {status_color};
                                font-size:0.78rem;">
                        <div style="color:#4fc3f7;font-weight:700;">{f["flight_id"]}</div>
                        <div style="color:#b0c4d8;">{f["airline"][:8] if f["airline"] else "—"}</div>
                        <div style="color:#e0e6f0;">{f["sched"]}</div>
                        <div style="color:{status_color};font-weight:600;">{status_text}</div>
                    </div>
                    ''', unsafe_allow_html=True)

# fids_panel()  # 데모: odcloud FIDS API 폐기(404 미등록 서비스) → 화면에서 숨김


# ── 푸터 ──
st.markdown("---")
st.markdown(f"""
<div style="display:flex;justify-content:space-between;align-items:center;font-size:0.72rem;color:#4a6080;padding:4px 0;">
    <div>✈️ 항공: <a href="https://adsb.lol" style="color:#4a6080;">adsb.lol</a> &nbsp;|&nbsp; 🌤️ 기상청 초단기예보 &nbsp;|&nbsp; 🛫 국토교통부 공공데이터 &nbsp;|&nbsp; 🏢 인천·한국공항공사</div>
    <div>🕐 {datetime.now(KST).strftime("%H:%M:%S")} KST &nbsp;|&nbsp; SkyWatch v3.0</div>
</div>
""", unsafe_allow_html=True)
