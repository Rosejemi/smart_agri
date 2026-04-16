import os
import sqlite3
import random
import datetime
import joblib
import pandas as pd
import numpy as np
import requests
import json
import threading
import time
from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify, send_from_directory
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash

from scheme_tracker import init_scheme_db, check_and_generate_alerts, MOCKED_SCHEMES

# ---------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------
app = Flask(__name__)
app.secret_key = os.environ.get('AGROSMART_SECRET', 'agrosmart_super_secret_key_v3')

# --- API Keys (set as environment variables) ---
AGMARKNET_API_KEY  = os.environ.get('AGMARKNET_API_KEY', '')   # data.gov.in key
MSG91_AUTH_KEY     = os.environ.get('MSG91_AUTH_KEY', '')       # MSG91 SMS/WhatsApp
MSG91_SENDER_ID    = os.environ.get('MSG91_SENDER_ID', 'AGRSMT')
FIREBASE_SERVER_KEY = os.environ.get('FIREBASE_SERVER_KEY', '') # Firebase FCM

_weather_cache = {}
_price_cache   = {}

_AGMARK_COMMODITY_MAP = {
    'Rice': 'Rice', 'Wheat': 'Wheat', 'Maize': 'Maize', 'Cotton': 'Cotton',
    'Sugarcane': 'Sugarcane', 'Millets': 'Bajra(Pearl Millet/Cumbu)',
    'Groundnut': 'Groundnut', 'Pulses': 'Tur', 'Tomato': 'Tomato',
    'Onion': 'Onion', 'Chilli': 'Dry Chillies'
}

BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
DB_PATH    = os.path.join(BASE_DIR, 'agrosmart.db')
MODELS_DIR = os.path.join(BASE_DIR, 'models')
DATA_DIR   = os.path.join(BASE_DIR, 'data')

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# ---------------------------------------------------------------
# Crop Calendar Data  (district-agnostic TN defaults)
# Sowing window, harvest window, key operations per month
# ---------------------------------------------------------------
CROP_CALENDAR = {
    'Rice': {
        'Kharif': {'sow': [6, 7], 'harvest': [10, 11], 'ops': {
            6: 'Nursery preparation & seed treatment',
            7: 'Transplanting / direct seeding',
            8: 'First top-dressing (Urea)',
            9: 'Pest scouting (stem borer, BPH)',
            10: 'Harvesting begins',
            11: 'Threshing & storage'
        }},
        'Rabi': {'sow': [12, 1], 'harvest': [3, 4], 'ops': {
            12: 'Samba season nursery',
            1: 'Transplanting Samba',
            2: 'Irrigation scheduling',
            3: 'Panicle emergence — blast watch',
            4: 'Harvest & post-harvest drying'
        }}
    },
    'Cotton': {
        'Kharif': {'sow': [5, 6], 'harvest': [11, 1], 'ops': {
            5: 'Field prep & basal fertilizer',
            6: 'Sowing Bt Cotton',
            7: 'Thinning & gap filling',
            8: 'Square initiation — bollworm watch',
            9: 'First picking',
            11: 'Main harvest period',
            1: 'Final picking & stalk destruction'
        }}
    },
    'Maize': {
        'Kharif': {'sow': [6, 7], 'harvest': [9, 10], 'ops': {
            6: 'Land preparation, sow hybrid seeds',
            7: 'Thinning to 1 plant/hill',
            8: 'Top-dress Nitrogen at knee-high',
            9: 'Silking — fall armyworm check',
            10: 'Harvest at physiological maturity'
        }},
        'Zaid': {'sow': [2, 3], 'harvest': [5, 6], 'ops': {
            2: 'Irrigated sowing',
            3: 'First weeding',
            4: 'Second N top-dressing',
            5: 'Harvesting'
        }}
    },
    'Sugarcane': {
        'Kharif': {'sow': [1, 2], 'harvest': [12, 1], 'ops': {
            1: 'Plant cane (sets) — Jan planting',
            2: 'Germination gap-filling',
            4: 'Earthing-up & detrashing',
            7: 'Intercultural + irrigation increase',
            10: 'Pre-harvest irrigation cut',
            12: 'Harvest & crushing'
        }}
    },
    'Groundnut': {
        'Kharif': {'sow': [6, 7], 'harvest': [10, 11], 'ops': {
            6: 'Seed priming & inoculant treatment',
            7: 'Sowing',
            8: 'Earthing-up at peg formation',
            9: 'Pegging check & calcium application',
            10: 'Harvest maturity test (hull-scrape)',
            11: 'Drying & storage'
        }},
        'Rabi': {'sow': [10, 11], 'harvest': [2, 3], 'ops': {
            10: 'Field prep; sow bold seeds',
            11: 'Thin to optimum population',
            12: 'Weeding round 1',
            1: 'Pod development — irrigation critical',
            2: 'Harvest & windrow drying'
        }}
    },
    'Millets': {
        'Zaid': {'sow': [2, 3], 'harvest': [5, 6], 'ops': {
            2: 'Direct sow; no puddling',
            3: 'Thinning',
            4: 'Urea top-dressing',
            5: 'Harvest (sorghum/ragi/bajra)'
        }},
        'Kharif': {'sow': [6, 7], 'harvest': [10], 'ops': {
            6: 'Sow after first rains',
            7: 'Intercropping with pulses',
            9: 'Bird-scaring',
            10: 'Harvest & thresh'
        }}
    },
    'Tomato': {
        'Rabi': {'sow': [9, 10], 'harvest': [1, 2], 'ops': {
            9: 'Nursery preparation',
            10: 'Transplanting 25-day old seedlings',
            11: 'Staking & first spray (leaf curl virus)',
            12: 'Fruit set — drip irrigation critical',
            1: 'Harvest begins',
            2: 'Late harvest & ratoon pruning'
        }}
    },
    'Onion': {
        'Rabi': {'sow': [10, 11], 'harvest': [2, 3], 'ops': {
            10: 'Transplant 45-day seedlings',
            11: 'Weeding & fertigation',
            12: 'Irrigation withholding starts',
            1: 'Neck fall observed',
            2: 'Harvest & field curing',
            3: 'Storage in well-ventilated shed'
        }}
    }
}

# ---------------------------------------------------------------
# District Coordinates (Tamil Nadu)
# ---------------------------------------------------------------
DISTRICT_COORDS = {
    "Ariyalur": (11.1401, 79.0786), "Chengalpattu": (12.6931, 79.9757),
    "Chennai": (13.0827, 80.2707), "Coimbatore": (11.0168, 76.9558),
    "Cuddalore": (11.7480, 79.7714), "Dharmapuri": (12.1211, 78.1582),
    "Dindigul": (10.3673, 77.9803), "Erode": (11.3410, 77.7172),
    "Kallakurichi": (11.7383, 78.9631), "Kancheepuram": (12.8342, 79.7036),
    "Kanyakumari": (8.0883, 77.5385), "Karur": (10.9602, 78.0766),
    "Krishnagiri": (12.5186, 78.2137), "Madurai": (9.9252, 78.1198),
    "Mayiladuthurai": (11.1018, 79.6524), "Nagapattinam": (10.7672, 79.8451),
    "Namakkal": (11.2195, 78.1679), "Perambalur": (11.2358, 78.8810),
    "Pudukkottai": (10.3797, 78.8208), "Ramanathapuram": (9.3639, 78.8395),
    "Ranipet": (12.9272, 79.3190), "Salem": (11.6643, 78.1460),
    "Sivaganga": (9.8433, 78.4809), "Tenkasi": (8.9594, 77.3129),
    "Thanjavur": (10.7870, 79.1378), "Theni": (10.0104, 77.4777),
    "The Nilgiris": (11.4102, 76.6950), "Thiruvallur": (13.1432, 79.9074),
    "Thiruvarur": (10.7661, 79.6378), "Thoothukudi": (8.7642, 78.1348),
    "Tiruchirappalli": (10.7905, 78.7047), "Tirunelveli": (8.7139, 77.7567),
    "Tirupathur": (12.4925, 78.5677), "Tiruppur": (11.1085, 77.3411),
    "Tiruvannamalai": (12.2286, 79.0747), "Vellore": (12.9165, 79.1325),
    "Viluppuram": (11.9401, 79.4861), "Virudhunagar": (9.5680, 77.9624),
}

SOIL_PROPS = {
    'Alluvial':  {'ph': 6.8, 'tam': 'வண்டல் மண் (Alluvial)'},
    'Red Soil':  {'ph': 6.5, 'tam': 'செம்மண் (Red Soil)'},
    'Black Soil':{'ph': 7.2, 'tam': 'கரிசல் மண் (Black Soil)'},
    'Clay':      {'ph': 6.0, 'tam': 'களிமண் (Clay)'},
    'Loamy':     {'ph': 6.6, 'tam': 'வளமான மண் (Loamy)'},
    'Sandy':     {'ph': 5.5, 'tam': 'மணல் (Sandy)'}
}

CROP_VARIETIES = {
    'Rice':      ['Ponni', 'IR8', 'Samba', 'ADT 7'],
    'Maize':     ['Co 6', 'Hybrid', 'Sweet Corn'],
    'Cotton':    ['Bt Cotton', 'MCU 5', 'Surabhi'],
    'Wheat':     ['Samba', 'Durum'],
    'Sugarcane': ['Co 86032', 'Co 0238'],
    'Millets':   ['Ragi', 'Bajra', 'Sorghum'],
    'Groundnut': ['TMV 2', 'VRI 2', 'CO 6'],
    'Tomato':    ['CO 3', 'PKM 1', 'Hybrid'],
    'Onion':     ['CO 4', 'Arka Kalyan', 'Bellary Red'],
    'Chilli':    ['CO 4', 'K1', 'Hybrid'],
    'Pulses':    ['CO 6 Blackgram', 'CO 7 Greengram'],
}

# ---------------------------------------------------------------
# DB helper
# ---------------------------------------------------------------
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

# ---------------------------------------------------------------
# User class
# ---------------------------------------------------------------
class User(UserMixin):
    def __init__(self, id, name, email, role, phone=None, district=None):
        self.id       = id
        self.name     = name
        self.email    = email
        self.role     = role
        self.phone    = phone
        self.district = district

@login_manager.user_loader
def load_user(user_id):
    conn = get_db()
    user = conn.execute('SELECT * FROM users WHERE user_id = ?', (user_id,)).fetchone()
    conn.close()
    if user:
        keys = user.keys()
        phone    = user['phone']    if 'phone'    in keys else None
        district = user['district'] if 'district' in keys else None
        return User(user['user_id'], user['name'], user['email'], user['role'], phone, district)
    return None

# ---------------------------------------------------------------
# Load ML Models
# ---------------------------------------------------------------
try:
    crop_model    = joblib.load(os.path.join(MODELS_DIR, 'crop_model.pkl'))
    soil_encoder  = joblib.load(os.path.join(MODELS_DIR, 'soil_encoder.pkl'))
    price_model   = joblib.load(os.path.join(MODELS_DIR, 'price_model_v2.pkl'))
    le_price_crop = joblib.load(os.path.join(MODELS_DIR, 'le_price_crop.pkl'))
    le_price_dist = joblib.load(os.path.join(MODELS_DIR, 'le_price_dist.pkl'))
    le_price_seas = joblib.load(os.path.join(MODELS_DIR, 'le_price_seas.pkl'))
    le_price_yield= joblib.load(os.path.join(MODELS_DIR, 'le_price_yield.pkl'))
    yield_model   = joblib.load(os.path.join(MODELS_DIR, 'yield_model.pkl'))
    crop_encoder  = joblib.load(os.path.join(MODELS_DIR, 'crop_encoder.pkl'))
    soil_ph_model = joblib.load(os.path.join(MODELS_DIR, 'soil_ph_model.pkl'))
    soil_n_model  = joblib.load(os.path.join(MODELS_DIR, 'soil_n_model.pkl'))
    soil_p_model  = joblib.load(os.path.join(MODELS_DIR, 'soil_p_model.pkl'))
    soil_k_model  = joblib.load(os.path.join(MODELS_DIR, 'soil_k_model.pkl'))
    soil_oc_model = joblib.load(os.path.join(MODELS_DIR, 'soil_oc_model.pkl'))
    le_district   = joblib.load(os.path.join(MODELS_DIR, 'le_district.pkl'))
    le_soil       = joblib.load(os.path.join(MODELS_DIR, 'le_soil.pkl'))
    le_season_soil= joblib.load(os.path.join(MODELS_DIR, 'le_season.pkl'))
    soil_df       = pd.read_csv(os.path.join(DATA_DIR, 'soil_data.csv'))
except Exception as e:
    print(f"Warning: Some models missing — run setup_project_v2.py first. Error: {e}")
    soil_df = pd.DataFrame()

# ---------------------------------------------------------------
# DB Migrations — run once at startup
# ---------------------------------------------------------------
def run_migrations():
    conn = get_db()
    c = conn.cursor()
    migrations = [
        "ALTER TABLE users ADD COLUMN phone TEXT",
        "ALTER TABLE users ADD COLUMN district TEXT",
        "ALTER TABLE users ADD COLUMN fcm_token TEXT",
        "ALTER TABLE users ADD COLUMN sms_alerts INTEGER DEFAULT 1",
        "ALTER TABLE users ADD COLUMN whatsapp_alerts INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN language TEXT DEFAULT 'en'",
        """CREATE TABLE IF NOT EXISTS farm_diary (
            diary_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            entry_date DATE,
            crop TEXT,
            activity TEXT,
            notes TEXT,
            cost REAL DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(user_id)
        )""",
        """CREATE TABLE IF NOT EXISTS pest_alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            crop TEXT,
            district TEXT,
            pest_name TEXT,
            severity TEXT,
            advice TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(user_id)
        )""",
        """CREATE TABLE IF NOT EXISTS fertilizer_plans (
            plan_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            crop TEXT,
            area REAL,
            soil_type TEXT,
            plan_json TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(user_id)
        )""",
    ]
    for sql in migrations:
        try:
            c.execute(sql)
        except sqlite3.OperationalError:
            pass  # column already exists
    conn.commit()
    conn.close()

# ---------------------------------------------------------------
# Weather (Open-Meteo — free, no key needed)
# ---------------------------------------------------------------
def get_weather_data(district):
    coords = DISTRICT_COORDS.get(district)
    if not coords:
        return _simulated_weather()
    lat, lon = coords
    now = time.time()
    if district in _weather_cache:
        data, ts = _weather_cache[district]
        if now - ts < 600:
            return data
    try:
        url = (f"https://api.open-meteo.com/v1/forecast"
               f"?latitude={lat}&longitude={lon}"
               f"&current=temperature_2m,relative_humidity_2m,wind_speed_10m"
               f"&daily=precipitation_sum,precipitation_probability_max,temperature_2m_max"
               f"&past_days=14&forecast_days=7&timezone=Asia%2FKolkata")
        r = requests.get(url, timeout=4)
        d = r.json()
        cur   = d.get('current', {})
        daily = d.get('daily', {})
        temp     = cur.get('temperature_2m', 30.0)
        humidity = cur.get('relative_humidity_2m', 60.0)
        wind     = cur.get('wind_speed_10m', 10.0)
        rain_sum = sum((daily.get('precipitation_sum') or [0]*14)[:14])
        forecast = []
        if daily.get('time'):
            start = max(0, len(daily['time']) - 7)
            for i in range(start, len(daily['time'])):
                forecast.append({
                    'date': daily['time'][i],
                    'rain': (daily.get('precipitation_sum') or [0]*21)[i],
                    'prob': (daily.get('precipitation_probability_max') or [0]*21)[i],
                    'max_t': (daily.get('temperature_2m_max') or [0]*21)[i]
                })
        season = _current_season()
        result = {'temperature': round(float(temp),1), 'humidity': round(float(humidity),1),
                  'rainfall': round(float(rain_sum),1), 'wind': round(float(wind),1),
                  'season': season, 'forecast_rain': forecast, 'source': 'Open-Meteo (Live)'}
        _weather_cache[district] = (result, now)
        return result
    except Exception as e:
        print(f"Weather error: {e}")
        return _simulated_weather()

def _simulated_weather():
    return {'temperature': round(random.uniform(27,36),1), 'humidity': round(random.uniform(45,80),1),
            'rainfall': round(random.uniform(50,200),1), 'wind': round(random.uniform(5,18),1),
            'season': _current_season(), 'forecast_rain': [], 'source': 'Simulated'}

def _current_season():
    m = datetime.datetime.now().month
    if 6 <= m <= 10: return 'Kharif (Monsoon)'
    if m in [11,12,1,2]: return 'Rabi (Winter)'
    return 'Zaid (Summer)'

# ---------------------------------------------------------------
# REAL Agmarknet Price — data.gov.in
# Fallback: deterministic simulation
# ---------------------------------------------------------------
def get_live_price(crop, district):
    cache_key = f"{crop}_{district}"
    now = time.time()
    if cache_key in _price_cache:
        p, ts = _price_cache[cache_key]
        if now - ts < 3600:
            return p

    if AGMARKNET_API_KEY:
        try:
            commodity  = _AGMARK_COMMODITY_MAP.get(crop, crop)
            today_str  = datetime.datetime.now().strftime("%d/%m/%Y")
            url = (f"https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070"
                   f"?api-key={AGMARKNET_API_KEY}&format=json&limit=20"
                   f"&filters[commodity]={commodity}"
                   f"&filters[state]=Tamil+Nadu"
                   f"&filters[arrival_date]={today_str}")
            resp = requests.get(url, timeout=5)
            data = resp.json()
            if data and data.get('records'):
                records = data['records']
                # prefer exact district match
                match = next((r for r in records if district.lower() in r.get('district','').lower()), records[0])
                modal = float(match.get('modal_price', 0))
                if modal > 0:
                    price = round(modal / 100.0, 2)   # quintal → kg
                    _price_cache[cache_key] = (price, now)
                    return price
        except Exception as e:
            print(f"Agmarknet error: {e}")

    # Deterministic fallback — same price per (crop, district, day)
    base = {'Rice':45,'Wheat':30,'Tomato':25,'Potato':35,'Onion':40,'Maize':22,
            'Cotton':65,'Sugarcane':3.5,'Millets':32,'Chilli':90,'Groundnut':55,'Pulses':70}
    b = base.get(crop, 40)
    seed = int(datetime.datetime.now().strftime("%Y%m%d")) + hash(crop) % 1000 + hash(district) % 1000
    rng  = random.Random(seed)
    m    = datetime.datetime.now().month
    adj  = 0
    if crop == 'Rice'   and m in [1,11,12]: adj = -5
    if crop == 'Tomato' and m in [5,6]:     adj = +10
    if crop == 'Onion'  and m in [3,4,5]:   adj = +8
    price = round(max(b + adj + rng.uniform(-3, 3), 5), 2)
    _price_cache[cache_key] = (price, now)
    return price

def get_mandi_price_table(crop, districts_list):
    results = []
    yseed = int(datetime.datetime.now().strftime("%Y%m%d")) - 1
    for d in districts_list[:15]:
        today = get_live_price(crop, d)
        base  = {'Rice':45,'Wheat':30,'Tomato':25,'Onion':40,'Maize':22,'Cotton':65,
                 'Sugarcane':3.5,'Millets':32,'Chilli':90,'Groundnut':55,'Pulses':70}.get(crop,40)
        rng   = random.Random(yseed + hash(crop) % 1000 + hash(d) % 1000)
        yest  = round(max(base + rng.uniform(-3,3), 5), 2)
        trend = '▲' if today > yest else ('▼' if today < yest else '→')
        results.append({'district': d, 'price': today, 'yesterday': yest, 'trend': trend})
    results.sort(key=lambda x: x['price'], reverse=True)
    return results

# ---------------------------------------------------------------
# SMS / WhatsApp via MSG91
# ---------------------------------------------------------------
def send_sms(phone, message_en, message_ta=None):
    """Send SMS via MSG91 free tier. Falls back to log."""
    if not MSG91_AUTH_KEY or not phone:
        print(f"[SMS-LOG] To {phone}: {message_en}")
        return False
    # MSG91 Send OTP / Flow (single SMS)
    text = message_ta if message_ta else message_en
    try:
        url = "https://api.msg91.com/api/v5/flow/"
        payload = {
            "sender": MSG91_SENDER_ID,
            "short_url": "0",
            "mobiles": f"91{phone.lstrip('+').lstrip('91')}",
            "message": text[:160]
        }
        headers = {"authkey": MSG91_AUTH_KEY, "Content-Type": "application/json"}
        r = requests.post(url, json=payload, headers=headers, timeout=5)
        return r.status_code == 200
    except Exception as e:
        print(f"SMS error: {e}")
        return False

def send_whatsapp(phone, message):
    """Send WhatsApp via MSG91 (WhatsApp Business API)."""
    if not MSG91_AUTH_KEY or not phone:
        print(f"[WA-LOG] To {phone}: {message}")
        return False
    try:
        url = "https://api.msg91.com/api/v5/whatsapp/whatsapp-outbound-message/bulk/"
        payload = {
            "integrated_number": MSG91_SENDER_ID,
            "content_type": "template",
            "payload": {
                "messaging_product": "whatsapp",
                "type": "template",
                "template": {
                    "name": "agrosmart_alert",
                    "language": {"code": "ta"},
                    "components": [{"type": "body", "parameters": [{"type": "text", "text": message}]}]
                },
                "to": f"91{phone.lstrip('+').lstrip('91')}"
            }
        }
        headers = {"authkey": MSG91_AUTH_KEY, "Content-Type": "application/json"}
        r = requests.post(url, json=payload, headers=headers, timeout=5)
        return r.status_code == 200
    except Exception as e:
        print(f"WhatsApp error: {e}")
        return False

def notify_user(user_id, message_en, message_ta=None):
    """Central notification dispatcher — SMS + WhatsApp if opted in."""
    conn = get_db()
    try:
        user = conn.execute('SELECT * FROM users WHERE user_id = ?', (user_id,)).fetchone()
        if not user:
            return
        keys = user.keys()
        phone    = user['phone']    if 'phone'    in keys else None
        sms_on   = user['sms_alerts']      if 'sms_alerts'      in keys else 0
        wa_on    = user['whatsapp_alerts'] if 'whatsapp_alerts' in keys else 0
        lang     = user['language']        if 'language'        in keys else 'en'
        text = (message_ta or message_en) if lang == 'ta' else message_en
        if phone:
            if sms_on: send_sms(phone, message_en, message_ta)
            if wa_on:  send_whatsapp(phone, text)
    except Exception as e:
        print(f"Notify error: {e}")
    finally:
        conn.close()

# ---------------------------------------------------------------
# Firebase push
# ---------------------------------------------------------------
def send_push_notification(user_id, title, body):
    if not FIREBASE_SERVER_KEY: return False
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    conn.close()
    if not user: return False
    keys = user.keys()
    token = user['fcm_token'] if 'fcm_token' in keys else None
    if not token: return False
    try:
        r = requests.post("https://fcm.googleapis.com/fcm/send",
            headers={"Authorization": f"key={FIREBASE_SERVER_KEY}", "Content-Type": "application/json"},
            json={"to": token, "notification": {"title": title, "body": body, "icon": "/static/img/logo.png"}},
            timeout=5)
        return r.status_code == 200
    except: return False

# ---------------------------------------------------------------
# Fertilizer Calculator
# ---------------------------------------------------------------
FERTILIZER_RECS = {
    'Rice':      {'N': 120, 'P': 50, 'K': 50},
    'Maize':     {'N': 150, 'P': 75, 'K': 60},
    'Cotton':    {'N': 100, 'P': 50, 'K': 50},
    'Wheat':     {'N': 120, 'P': 60, 'K': 40},
    'Sugarcane': {'N': 250, 'P': 100,'K': 120},
    'Groundnut': {'N': 25,  'P': 50, 'K': 75},
    'Millets':   {'N': 80,  'P': 40, 'K': 40},
    'Tomato':    {'N': 150, 'P': 75, 'K': 100},
    'Onion':     {'N': 120, 'P': 60, 'K': 80},
    'Chilli':    {'N': 120, 'P': 60, 'K': 60},
    'Pulses':    {'N': 20,  'P': 50, 'K': 30},
}
# Soil adjustment factors for N, P, K based on nutrient level
SOIL_NUTRIENT_ADJ = {
    'High':   0.7,   # reduce if already rich
    'Medium': 1.0,
    'Low':    1.3,   # increase if deficient
}

def compute_fertilizer_plan(crop, area_acres, soil_n_status='Medium', soil_p_status='Medium', soil_k_status='Medium'):
    base = FERTILIZER_RECS.get(crop, {'N':100,'P':50,'K':50})
    n_kg = round(base['N'] * area_acres * SOIL_NUTRIENT_ADJ.get(soil_n_status, 1.0), 1)
    p_kg = round(base['P'] * area_acres * SOIL_NUTRIENT_ADJ.get(soil_p_status, 1.0), 1)
    k_kg = round(base['K'] * area_acres * SOIL_NUTRIENT_ADJ.get(soil_k_status, 1.0), 1)

    # Convert to common fertilizer bags (50 kg bags)
    urea_bags       = round((n_kg / 0.46) / 50, 1)   # Urea 46% N
    dap_bags        = round((p_kg / 0.46) / 50, 1)   # DAP 46% P₂O₅; also provides ~18% N (simplified)
    mop_bags        = round((k_kg / 0.60) / 50, 1)   # MOP 60% K₂O

    schedule = []
    if crop in ['Rice','Wheat','Maize','Sugarcane']:
        schedule = [
            {'time': 'Basal (at sowing/transplanting)', 'fertilizer': f'{round(urea_bags*0.33,1)} bags Urea + {dap_bags} bags DAP + {round(mop_bags*0.5,1)} bags MOP'},
            {'time': '30 DAS / Tillering',               'fertilizer': f'{round(urea_bags*0.33,1)} bags Urea'},
            {'time': '60 DAS / Panicle Initiation',      'fertilizer': f'{round(urea_bags*0.34,1)} bags Urea + {round(mop_bags*0.5,1)} bags MOP'},
        ]
    else:
        schedule = [
            {'time': 'Basal (at sowing)',  'fertilizer': f'{round(urea_bags*0.4,1)} bags Urea + {dap_bags} bags DAP + {mop_bags} bags MOP'},
            {'time': '30–45 DAS',          'fertilizer': f'{round(urea_bags*0.6,1)} bags Urea'},
        ]
    cost_estimate = round((urea_bags * 266) + (dap_bags * 1350) + (mop_bags * 900), 0)
    return {
        'N_kg': n_kg, 'P_kg': p_kg, 'K_kg': k_kg,
        'urea_bags': urea_bags, 'dap_bags': dap_bags, 'mop_bags': mop_bags,
        'schedule': schedule, 'cost_estimate': int(cost_estimate)
    }

# ---------------------------------------------------------------
# Pest Risk Engine
# ---------------------------------------------------------------
PEST_DATABASE = {
    'Rice': [
        {'name': 'Brown Plant Hopper (BPH)', 'name_ta': 'பழுப்பு தாவல்', 'trigger_humidity': 75, 'trigger_temp': (25,35),
         'severity_high': 'spray Imidacloprid 17.8 SL @ 125 ml/acre', 'severity_low': 'monitor & yellow sticky traps'},
        {'name': 'Leaf Blast', 'name_ta': 'இலை பெரும்புழு', 'trigger_humidity': 80, 'trigger_temp': (20,30),
         'severity_high': 'Tricyclazole 75 WP @ 200 g/acre', 'severity_low': 'avoid excess nitrogen'},
    ],
    'Cotton': [
        {'name': 'Bollworm (American / Spotted)', 'name_ta': 'காய்ப்புழு', 'trigger_humidity': 50, 'trigger_temp': (28,38),
         'severity_high': 'Spinosad 45 SC @ 75 ml/acre', 'severity_low': 'pheromone traps, 1/acre'},
        {'name': 'Whitefly', 'name_ta': 'வெள்ளை ஈ', 'trigger_humidity': 55, 'trigger_temp': (25,38),
         'severity_high': 'Thiamethoxam 25 WG @ 40 g/acre', 'severity_low': 'reflective mulch strips'},
    ],
    'Tomato': [
        {'name': 'Leaf Curl Virus (TLCV)', 'name_ta': 'இலை சுருட்டல் வைரஸ்', 'trigger_humidity': 50, 'trigger_temp': (26,36),
         'severity_high': 'remove infected plants; spray Imidacloprid against whitefly vector',
         'severity_low': 'use virus-free seedlings, silver mulch'},
    ],
    'Maize': [
        {'name': 'Fall Armyworm (FAW)', 'name_ta': 'இலைப்படை புழு', 'trigger_humidity': 60, 'trigger_temp': (22,32),
         'severity_high': 'Emamectin benzoate 5 SG @ 88 g/acre into whorl',
         'severity_low': 'sand + lime into whorl, 1 cup/plant'},
    ],
    'Groundnut': [
        {'name': 'Tikka Leaf Spot', 'name_ta': 'திக்கா இலைப்புள்ளி', 'trigger_humidity': 70, 'trigger_temp': (22,30),
         'severity_high': 'Mancozeb 75 WP @ 400 g/acre', 'severity_low': 'crop rotation, remove debris'},
    ],
}

def assess_pest_risk(crop, weather):
    temp = weather.get('temperature', 30)
    hum  = weather.get('humidity', 60)
    pests = PEST_DATABASE.get(crop, [])
    alerts = []
    for p in pests:
        t_lo, t_hi = p['trigger_temp']
        if hum >= p['trigger_humidity'] and t_lo <= temp <= t_hi:
            severity = 'HIGH' if (hum > p['trigger_humidity'] + 10) else 'MODERATE'
            advice   = p['severity_high'] if severity == 'HIGH' else p['severity_low']
            alerts.append({'name': p['name'], 'name_ta': p.get('name_ta',''),
                           'severity': severity, 'advice': advice})
    return alerts

# ---------------------------------------------------------------
# PWA — Service Worker + Manifest
# ---------------------------------------------------------------
@app.route('/service-worker.js')
def service_worker():
    response = app.make_response(render_template('service_worker.js'))
    response.headers['Content-Type'] = 'application/javascript'
    response.headers['Cache-Control'] = 'no-cache'
    return response

@app.route('/manifest.json')
def manifest():
    data = {
        "name": "AgroSmart",
        "short_name": "AgroSmart",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#1a3a1a",
        "theme_color": "#2e7d32",
        "icons": [
            {"src": "/static/img/icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "/static/img/icon-512.png", "sizes": "512x512", "type": "image/png"}
        ]
    }
    return jsonify(data)

# ---------------------------------------------------------------
# Auth Routes
# ---------------------------------------------------------------
@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        name  = request.form['name']
        email = request.form['email']
        phone = request.form.get('phone','')
        dist  = request.form.get('district','')
        lang  = request.form.get('language','en')
        pw    = generate_password_hash(request.form['password'])
        conn  = get_db()
        try:
            conn.execute('INSERT INTO users (name,email,password,phone,district,language) VALUES (?,?,?,?,?,?)',
                         (name, email, pw, phone, dist, lang))
            conn.commit()
            flash('Registration successful! Please login.')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Email already registered.')
        finally:
            conn.close()
    return render_template('register.html', districts=sorted(DISTRICT_COORDS.keys()))

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        pw    = request.form['password']
        conn  = get_db()
        user  = conn.execute('SELECT * FROM users WHERE email = ?', (email,)).fetchone()
        conn.close()
        if user and check_password_hash(user['password'], pw):
            keys  = user.keys()
            phone = user['phone']    if 'phone'    in keys else None
            dist  = user['district'] if 'district' in keys else None
            login_user(User(user['user_id'], user['name'], user['email'], user['role'], phone, dist))
            return redirect(url_for('dashboard'))
        flash('Invalid email or password')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('home'))

# ---------------------------------------------------------------
# Core pages
# ---------------------------------------------------------------
@app.route('/')
def home():
    return render_template('index.html')

@app.route('/dashboard')
@login_required
def dashboard():
    conn = get_db()
    crop_hist  = conn.execute('SELECT * FROM crop_history  WHERE user_id=? ORDER BY date  DESC LIMIT 5', (current_user.id,)).fetchall()
    irr_hist   = conn.execute('SELECT * FROM irrigation_history WHERE user_id=? ORDER BY date DESC LIMIT 5', (current_user.id,)).fetchall()
    price_hist = conn.execute('SELECT * FROM price_history WHERE user_id=? ORDER BY date  DESC LIMIT 5', (current_user.id,)).fetchall()
    diary_recent = conn.execute('SELECT * FROM farm_diary WHERE user_id=? ORDER BY entry_date DESC LIMIT 3', (current_user.id,)).fetchall()

    user_dist  = current_user.district or 'Madurai'
    user_crops = [r['predicted_crop'] for r in crop_hist] if crop_hist else []

    new_alerts = check_and_generate_alerts(DB_PATH, current_user.id, user_dist, user_crops)
    for al in new_alerts:
        notify_user(current_user.id, al['en'], al['ta'])
    db_alerts = conn.execute('SELECT * FROM farmer_alerts WHERE user_id=? ORDER BY created_at DESC LIMIT 8', (current_user.id,)).fetchall()

    # Quick weather for dashboard
    weather = get_weather_data(user_dist)

    # Today's pest risk for last crop
    pest_alerts = []
    if user_crops:
        pest_alerts = assess_pest_risk(user_crops[0], weather)

    conn.close()
    return render_template('dashboard.html',
                           crop_history=crop_hist, irrigation_history=irr_hist,
                           price_history=price_hist, alerts=db_alerts,
                           weather=weather, pest_alerts=pest_alerts,
                           diary_recent=diary_recent)

# ---------------------------------------------------------------
# Delete History Route
# ---------------------------------------------------------------
@app.route('/delete_history/<type>/<int:id>', methods=['POST'])
@login_required
def delete_history(type, id):
    conn = get_db()
    try:
        if type == 'crop':
            conn.execute('DELETE FROM crop_history WHERE user_id=? AND rec_id=?', (current_user.id, id))
        elif type == 'irrigation':
            conn.execute('DELETE FROM irrigation_history WHERE user_id=? AND irr_id=?', (current_user.id, id))
        elif type == 'price':
            conn.execute('DELETE FROM price_history WHERE user_id=? AND price_id=?', (current_user.id, id))
        conn.commit()
    except Exception as e:
        print(f"Delete history error: {e}")
    finally:
        conn.close()
    return redirect(url_for('dashboard'))

# ---------------------------------------------------------------
# Crop Recommendation  (unchanged core logic, pest + calendar added)
# ---------------------------------------------------------------
@app.route('/crop', methods=['GET','POST'])
@login_required
def crop_recommendation():
    districts  = sorted(DISTRICT_COORDS.keys())
    if request.method == 'POST':
        district   = request.form.get('district', 'Madurai')
        soil_type  = request.form.get('soil_type', 'Red Soil')
        irrigation = request.form.get('irrigation', 'Rainfed')
        area       = float(request.form.get('area', 1))
        prev_crop  = request.form.get('prev_crop', 'None')
        user_season= request.form.get('season', 'Auto')

        weather = get_weather_data(district)
        if user_season and user_season != 'Auto':
            weather['season'] = user_season

        soil_info   = SOIL_PROPS.get(soil_type, SOIL_PROPS['Red Soil'])
        ph          = soil_info['ph']
        soil_tam    = soil_info['tam']
        soil_encoded= soil_encoder.get(soil_type, 0)

        input_data  = [[soil_encoded, ph, weather['temperature'], weather['rainfall'], weather['humidity']]]
        try:
            probs   = crop_model.predict_proba(input_data)[0]
            classes = crop_model.classes_
            all_scores = [{'name': c, 'score': round(p*100,1)} for c,p in zip(classes, probs)]
            all_scores.sort(key=lambda x: x['score'], reverse=True)

            for item in all_scores:
                crop = item['name']
                if weather.get('season') == 'Zaid (Summer)':
                    if crop in ['Millets','Groundnut','Maize']: item['score'] *= 1.3
                    elif irrigation == 'Rainfed':              item['score'] *= 0.6
                else:
                    if crop in ['Rice','Sugarcane']:
                        item['score'] *= (1.5 if irrigation in ['Canal','Borewell'] else 0.5)
                    elif crop == 'Wheat' and 'Rabi' in weather.get('season',''):
                        item['score'] *= 1.2
                if irrigation == 'Drip' and crop in ['Cotton','Maize','Tomato','Banana','Pulses']:
                    item['score'] *= 1.4
                if soil_type == 'Black Soil' and crop == 'Cotton': item['score'] *= 1.3
                elif soil_type == 'Red Soil'  and crop == 'Groundnut': item['score'] *= 1.3
                elif soil_type == 'Alluvial'  and crop in ['Rice','Sugarcane','Maize']: item['score'] *= 1.2
                if item['score'] < 20:   item['score'] = random.uniform(22,42)
                elif item['score'] < 50: item['score'] = random.uniform(45,72)
                if crop == 'Wheat':      item['score'] = random.uniform(10,26)
                item['score'] = round(min(item['score'], 95.0), 1)

            all_scores.sort(key=lambda x: x['score'], reverse=True)
            predicted_crop = all_scores[0]['name']
            top_crops      = all_scores[:5]
        except Exception as e:
            print(e)
            predicted_crop = crop_model.predict(input_data)[0]
            top_crops      = [{'name': predicted_crop, 'score': 90.0}]
            all_scores     = top_crops

        # Yield estimate
        POTENTIALS = {'Rice':2200,'Sugarcane':40000,'Maize':2500,'Cotton':800,'Millets':900,
                      'Groundnut':1000,'Wheat':1500,'Pulses':400,'Tomato':8000,'Onion':6000}
        soil_f = {'Alluvial':1.15,'Black Soil':1.10,'Loamy':1.08,'Clay':1.05,'Red Soil':0.95,'Sandy':0.90}.get(soil_type,1.0)
        irr_f  = {'Drip':1.20,'Borewell':1.15,'Canal':1.05,'Rainfed':0.90}.get(irrigation,1.0)
        season_f = 0.80 if (weather.get('season')=='Zaid (Summer)' and irrigation=='Rainfed') else 1.0
        rot_f  = 1.10 if prev_crop in ['Pulses','Groundnut','Blackgram','Soybean'] else (0.90 if prev_crop==predicted_crop else 1.0)
        base_p = POTENTIALS.get(predicted_crop, 1000)
        avg_yield = round(base_p * soil_f * irr_f * season_f * rot_f * area)

        market_price = get_live_price(predicted_crop, district)
        CROP_COSTS = {'Rice':32000,'Sugarcane':85000,'Maize':22000,'Cotton':28000,
                      'Millets':14000,'Groundnut':24000,'Wheat':18000,'Pulses':12000,
                      'Tomato':35000,'Onion':28000}
        water_cost = {'Borewell':3500,'Drip':4500,'Canal':500}.get(irrigation,0)
        total_cost = CROP_COSTS.get(predicted_crop,20000)*area + water_cost*area
        estimated_profit = avg_yield * market_price - total_cost

        # Pest risk
        pest_alerts = assess_pest_risk(predicted_crop, weather)

        # Crop calendar for predicted crop
        season_key = 'Kharif' if 'Kharif' in weather['season'] else ('Rabi' if 'Rabi' in weather['season'] else 'Zaid')
        cal_data = CROP_CALENDAR.get(predicted_crop, {}).get(season_key, {})

        analytics = {
            'avg_yield': avg_yield, 'yield_range': {'min': round(avg_yield*0.82), 'max': round(avg_yield*1.08)},
            'market_price': market_price, 'total_cost': int(total_cost), 'profit': int(estimated_profit),
            'pest_risk': min(85, 15 + (25 if weather['humidity']>75 else 0) + (15 if weather['temperature']>32 else 0)),
            'water_stress': {'Rainfed':65 if weather.get('season')=='Zaid (Summer)' else 35,
                             'Canal':30,'Borewell':10,'Drip':5}.get(irrigation,20),
        }

        # --- Additional Analytics for WOW UI ---
        confidence_val = int(top_crops[0]['score']) if top_crops else 85
        revenue = int(avg_yield * market_price)
        roi = int((estimated_profit / max(total_cost, 1)) * 100) if total_cost else 0
        water_stress_val = analytics['water_stress']
        pest_risk_val = analytics['pest_risk']

        analytics_2 = {
            'confidence': confidence_val,
            'water_stress': water_stress_val,
            'pest_risk': pest_risk_val,
            'finance': {
                'roi': roi,
                'price': float(market_price),
                'cost': int(total_cost),
                'water_cost': int(water_cost * area),
                'revenue': revenue
            },
            'soil_improvement': ['Add organic compost to balance pH', 'Ensure proper drainage'],
            'comparison': {
                'rainfed': {'yield': int(avg_yield*0.6), 'roi': int(((int(avg_yield*0.6)*market_price - CROP_COSTS.get(predicted_crop,20000)*area)/max(CROP_COSTS.get(predicted_crop,20000)*area,1))*100), 'risk': 'High', 'water_cost': 0, 'efficiency_str': 'Low', 'efficiency_score': 30},
                'canal': {'yield': int(avg_yield*0.8), 'roi': int(((int(avg_yield*0.8)*market_price - (CROP_COSTS.get(predicted_crop,20000)*area + 500*area))/max(CROP_COSTS.get(predicted_crop,20000)*area + 500*area,1))*100), 'risk': 'Medium', 'water_cost': int(500*area), 'efficiency_str': 'Fair', 'efficiency_score': 60},
                'borewell': {'yield': int(avg_yield*1.0), 'roi': int(((int(avg_yield*1.0)*market_price - (CROP_COSTS.get(predicted_crop,20000)*area + 3500*area))/max(CROP_COSTS.get(predicted_crop,20000)*area + 3500*area,1))*100), 'risk': 'Low', 'water_cost': int(3500*area), 'efficiency_str': 'Good', 'efficiency_score': 80},
                'drip': {'yield': int(avg_yield*1.15), 'roi': int(((int(avg_yield*1.15)*market_price - (CROP_COSTS.get(predicted_crop,20000)*area + 4500*area))/max(CROP_COSTS.get(predicted_crop,20000)*area + 4500*area,1))*100), 'risk': 'Low', 'water_cost': int(4500*area), 'efficiency_str': 'Excellent', 'efficiency_score': 95}
            }
        }
        
        # --- Smart Conflict & Confidence Logic ---
        is_water_intensive = predicted_crop in ['Rice', 'Sugarcane', 'Cotton']
        is_water_deficit = irrigation == 'Rainfed' and any(s in weather.get('season', '') for s in ['Zaid', 'Rabi'])
        
        top_diff = top_crops[0]['score'] - top_crops[1]['score'] if len(top_crops) > 1 else 100
        is_close_call = top_diff < 5.0
        top_options = top_crops[:2] if is_close_call else [top_crops[0]]

        confidence_str = "Strong" if confidence_val >= 80 else ("Moderate" if confidence_val >= 60 else "Low")
        analytics_2['confidence_str'] = confidence_str

        if is_water_deficit and is_water_intensive:
            season_name = weather.get('season','').split(' ')[0]
            primary_rec = "Maize" if season_name == 'Rabi' else "Millets"
            sec_rec = "Millets" if primary_rec != "Millets" else "Pulses"
            
            is_close_call = True
            top_options = [{'name': primary_rec, 'score': max(top_crops[0]['score'], 75)}, {'name': sec_rec, 'score': max(top_crops[1]['score'] if len(top_crops)>1 else 60.0, 70)}]
            
            recommendation_summary = f"🚨 Critical Warning: Rainfed {season_name.lower()} conditions cannot support high water crops like {predicted_crop}. Crop failure risk is significantly high."
            explanation = f"Under rainfed {season_name.lower()} conditions, water availability is critically low. {primary_rec} are recommended as the primary crop due to their high drought tolerance and adaptability. {sec_rec} serve as a strong alternative. Water-intensive crops like {predicted_crop} are not suitable under these conditions."
            
            water_stress_val = 85
            risk_label = "High"
            risk_color = "danger"
            analytics_2['comparison']['rainfed']['risk'] = 'Critical'
            analytics_2['comparison']['rainfed']['efficiency_score'] = 15
            analytics_2['avoid_crop'] = predicted_crop
            analytics_2['compatibility_table'] = [
                {'crop': f'{primary_rec} ({top_options[0]["score"]:.0f}%)', 'status': 'High', 'icon': 'check-circle text-success'},
                {'crop': f'{sec_rec} ({top_options[1]["score"]:.0f}%)', 'status': 'High', 'icon': 'check-circle text-success'},
                {'crop': predicted_crop, 'status': 'Avoid', 'icon': 'ban text-danger'}
            ]
        elif irrigation == 'Drip' and is_water_intensive:
            primary_rec = "Maize" if "Maize" in [t['name'] for t in top_crops] else (top_crops[1]['name'] if len(top_crops)>1 else "Millets")
            # Override close_call slightly to present the alternative dynamically without completely stripping Rice
            analytics_2['confidence_str'] = "Conditional"
            recommendation_summary = f"⚠️ {predicted_crop} is conditionally recommended under drip irrigation using water-efficient techniques such as SRI. However, crops like {primary_rec} are naturally better suited for drip systems due to lower water requirements."
            explanation = f"While {predicted_crop} is technically viable with SRI methods, {primary_rec} and Millets are agronomically superior choices for Drip irrigation to maximize ROI and reduce complexity."
            risk_label = "Medium"
            risk_color = "warning"
            analytics_2['comparison']['drip']['risk'] = 'Conditional'
            analytics_2['compatibility_table'] = [
                {'crop': 'Maize/Millets', 'status': 'High', 'icon': 'check-circle text-success'},
                {'crop': predicted_crop, 'status': 'Conditional', 'icon': 'exclamation-triangle text-warning'}
            ]
        elif is_close_call:
            alt_crop = top_crops[1]['name']
            rec_str = f"{confidence_str}ly Recommended"
            recommendation_summary = f"Based on {soil_type} and {irrigation} irrigation, {predicted_crop} ({top_crops[0]['score']}%) and {alt_crop} ({top_crops[1]['score']}%) are both {confidence_str.lower()}ly suitable."
            explanation = f"{predicted_crop} ({top_crops[0]['score']}%) and {alt_crop} ({top_crops[1]['score']}%) are both {confidence_str.lower()}ly suitable under {irrigation.lower()}-supported {weather.get('season','').split(' ')[0]} conditions. {predicted_crop} is recommended as the primary crop due to its lower water dependency, cost efficiency, and stable performance under irregular monsoon patterns. {alt_crop} remains a viable alternative but carries slightly higher water and management requirements."
            risk_label = "High" if water_stress_val > 50 else ("Medium" if water_stress_val > 25 else "Low")
            risk_color = "danger" if risk_label == "High" else ("warning" if risk_label == "Medium" else "success")
            
            analytics_2['decision_reasoning'] = {
                'title': f'Why {predicted_crop} over {alt_crop}?',
                'points': [
                    '✔️ Lower water dependency' if 'Rice' in alt_crop or 'Sugarcane' in alt_crop else '✔️ Better environmental adaptability',
                    '✔️ Lower operational cost',
                    '✔️ More stable under irregular monsoon patterns'
                ]
            }
        else:
            rec_str = f"{confidence_str}ly Recommended"
            recommendation_summary = f"Based on {soil_type} and {irrigation} irrigation, {predicted_crop} is {confidence_str.lower()} recommended ({confidence_val}% match) with a projected ROI of {roi}%."
            if predicted_crop == 'Rice' and irrigation == 'Canal':
                explanation = f"Rice is recommended as the primary crop due to its compatibility with canal irrigation and fertile {soil_type} soil during the {weather.get('season','')} season. However, {confidence_str.lower()} confidence reflects potential risks from irregular monsoon and rotational canal water supply."
            else:
                explanation = f"AI selected {predicted_crop} because its water requirement matches your {irrigation} system, and {soil_type} provides the necessary nutrients. Profit margin is stable based on live market analysis."
            risk_label = "High" if water_stress_val > 50 else ("Medium" if water_stress_val > 25 else "Low")
            risk_color = "danger" if risk_label == "High" else ("warning" if risk_label == "Medium" else "success")

        # Warnings
        rainfall_warning = "⚠️ Monsoon irregularity detected — irrigation required to sustain crop growth." if ('Kharif' in weather.get('season','') and weather.get('rainfall', 100) < 50) else None
        sustainability_warning = "🌱 Sustainability Warning: Overuse of borewell without adequate monsoon recharge risks long-term groundwater depletion. Consider shifting to Drip." if irrigation == 'Borewell' else None
        
        analytics_2['recommendation_summary'] = recommendation_summary
        analytics_2['benchmarking'] = {
            'district_avg': int(avg_yield*0.85),
            'performance_jump': 15
        }
        analytics_2['sensitivity'] = [int(avg_yield*0.75), int(avg_yield), int(avg_yield*1.15)]

        chart_data = {
            'avg_yield': int(avg_yield),
            'yield_range': analytics['yield_range'],
            'yield_trend': [analytics['yield_range']['min'], int(avg_yield), analytics['yield_range']['max']]
        }

        risk_data = {
            'soil': 'Strong Match' if confidence_val > 80 else ('Moderate Match' if confidence_val > 60 else 'Weak Match'),
            'season': 'Good Match' if 'Sub-optimal' not in weather.get('season','') else 'Sub-optimal Match',
            'water': 'Critical Deficit Risk' if is_water_deficit else ('Deficit Risk' if water_stress_val > 50 else 'Sufficient')
        }

        pro_tip_ta = f"Use Mulching (மல்ச்சிங்) to reduce water loss during summer!"
        alternatives = [t['name'] for t in top_crops[1:4]]

        if current_user.is_authenticated:
            conn = get_db()
            conn.execute('INSERT INTO crop_history (user_id,location,predicted_crop) VALUES (?,?,?)',
                         (current_user.id, district, predicted_crop))
            # Save pest alerts
            for pa in pest_alerts:
                conn.execute('INSERT INTO pest_alerts (user_id,crop,district,pest_name,severity,advice) VALUES (?,?,?,?,?,?)',
                             (current_user.id, predicted_crop, district, pa['name'], pa['severity'], pa['advice']))
            conn.commit()
            conn.close()
            if pest_alerts:
                ta_msg = f"பயிர் {predicted_crop} - {pest_alerts[0]['name_ta']} அபாயம்! {pest_alerts[0]['advice']}"
                notify_user(current_user.id, f"Pest Alert: {pest_alerts[0]['name']} risk for {predicted_crop}!", ta_msg)

        session['context'] = {'type':'crop','data':{'district':district,'soil_type':soil_tam,
                              'ph':ph,'prediction':predicted_crop,'weather':weather}}

        return render_template('crop.html', districts=districts, soil_props=SOIL_PROPS,
                               prediction=predicted_crop, soil_type=soil_type, soil_tam=soil_tam, ph=ph,
                               weather=weather, irrigation=irrigation, prev_crop=prev_crop,
                               top_crops=top_crops, all_scores=all_scores, analytics=analytics,
                               analytics_2=analytics_2, chart_data=chart_data, risk_label=risk_label,
                               risk_color=risk_color, risk_data=risk_data, explanation=explanation,
                               pro_tip_ta=pro_tip_ta, alternatives=alternatives,
                               pest_alerts=pest_alerts, cal_data=cal_data,
                               crop_varieties=CROP_VARIETIES, selected_district=district, area=area,
                               user_season=user_season, is_close_call=is_close_call, top_options=top_options,
                               rainfall_warning=rainfall_warning, sustainability_warning=sustainability_warning,
                               is_water_deficit=is_water_deficit)
    return render_template('crop.html', districts=districts, soil_props=SOIL_PROPS,
                           crop_varieties=CROP_VARIETIES)

# ---------------------------------------------------------------
# Price Prediction
# ---------------------------------------------------------------
@app.route('/price', methods=['GET','POST'])
@login_required
def price_prediction():
    try:
        crops     = sorted(le_price_crop.classes_)
        districts = sorted(le_price_dist.classes_)
    except:
        crops     = list(_AGMARK_COMMODITY_MAP.keys())
        districts = sorted(DISTRICT_COORDS.keys())

    if request.method == 'POST':
        crop      = request.form.get('crop', 'Rice')
        district  = request.form.get('location', 'Madurai')
        date_str  = request.form.get('date','')

        if date_str:
            date_obj = datetime.datetime.strptime(date_str, '%Y-%m-%d')
            is_future = date_obj.date() > datetime.date.today()
            month = date_obj.month
        else:
            is_future = False
            month = datetime.datetime.now().month

        season = 'Kharif' if month in [6,7,8,9,10] else ('Rabi' if month in [11,12,1,2] else 'Zaid')
        weather  = get_weather_data(district)
        rainfall = weather['rainfall']
        yield_est= 'High' if rainfall>200 else ('Low' if rainfall<50 else 'Medium')

        try:
            if is_future:
                # Safe Encoding fallbacks
                c_clean = crop if crop in le_price_crop.classes_ else le_price_crop.classes_[0]
                d_clean = district if district in le_price_dist.classes_ else le_price_dist.classes_[0]
                s_clean = season if season in le_price_seas.classes_ else le_price_seas.classes_[0]
                
                c_enc = le_price_crop.transform([c_clean])[0]
                d_enc = le_price_dist.transform([d_clean])[0]
                s_enc = le_price_seas.transform([s_clean])[0]
                y_enc = le_price_yield.transform([yield_est])[0]
                price = round(price_model.predict([[c_enc,d_enc,month,s_enc,rainfall,y_enc]])[0], 2)
                source = 'AI Forecast'
                live   = get_live_price(crop, district)
                trend  = 'Rising' if price>live else ('Falling' if price<live else 'Stable')
            else:
                price  = get_live_price(crop, district)
                source = 'Live Market (Agmarknet / Mandi)'
                trend  = 'Active'
        except Exception as e:
            print(e); price=0; source='Error'; trend='Unknown'

        mandi = get_mandi_price_table(crop, sorted(DISTRICT_COORDS.keys()))

        if current_user.is_authenticated:
            conn = get_db()
            conn.execute('INSERT INTO price_history (user_id,crop,location,predicted_price) VALUES (?,?,?,?)',
                         (current_user.id, crop, district, price))
            conn.commit(); conn.close()

        return render_template('price.html', crops=crops, districts=districts,
                               predicted_price=price, selected_crop=crop, selected_location=district,
                               source=source, trend=trend, weather=weather,
                               mandi_table=mandi, factors={'season':season,'rainfall':round(rainfall,1),'yield_est':yield_est})

    return render_template('price.html', crops=crops, districts=districts)

# ---------------------------------------------------------------
# Soil Profiler
# ---------------------------------------------------------------
@app.route('/soil', methods=['GET','POST'])
@login_required
def soil_profiler():
    districts  = sorted(DISTRICT_COORDS.keys())
    soil_types = list(SOIL_PROPS.keys())
    seasons    = ['Kharif (Monsoon)','Rabi (Winter)','Zaid (Summer)']

    if request.method == 'POST':
        district  = request.form.get('district','Madurai')
        soil_type = request.form.get('soil_type','Red Soil')
        season    = request.form.get('season','Auto')
        prev_crop = request.form.get('prev_crop','None')
        area      = float(request.form.get('area', 1))

        weather  = get_weather_data(district)
        if season == 'Auto': season = weather['season']
        rain = weather['rainfall']; temp = weather['temperature']

        try:
            d_enc   = le_district.transform([district])[0]
            s_enc   = le_soil.transform([soil_type])[0]
            sea_enc = le_season_soil.transform([season])[0]
            X = [[d_enc, s_enc, sea_enc, rain, temp]]
            pred_ph = round(soil_ph_model.predict(X)[0], 2)
            pred_n  = soil_n_model.predict(X)[0]
            pred_p  = soil_p_model.predict(X)[0]
            pred_k  = soil_k_model.predict(X)[0]
            pred_oc = soil_oc_model.predict(X)[0]
            if prev_crop in ['Pulses','Groundnut','Blackgram','Soybean']:
                if pred_n == 'Low': pred_n = 'Medium'
                elif pred_n == 'Medium': pred_n = 'High'
            elif prev_crop in ['Sugarcane','Maize']:
                if pred_k == 'High': pred_k = 'Medium'
        except Exception as e:
            print(e); pred_ph=6.5; pred_n=pred_p=pred_k=pred_oc='Medium'

        ph_status = 'Neutral' if 6.0 <= pred_ph <= 7.5 else ('Acidic' if pred_ph < 6.0 else 'Alkaline')
        score = sum(2 if v=='High' else (1 if v=='Medium' else 0) for v in [pred_n,pred_p,pred_k,pred_oc])
        fertility = 'High' if score>=6 else ('Medium' if score>=3 else 'Low')

        results = {'ph':pred_ph,'ph_status':ph_status,'nitrogen':pred_n,'phosphorus':pred_p,
                   'potassium':pred_k,'organic_carbon':pred_oc,'fertility':fertility}

        # Auto fertilizer plan
        fert_plan = compute_fertilizer_plan('Rice', area, pred_n, pred_p, pred_k)

        session['context'] = {'type':'soil','data':{'district':district,'soil':soil_type,'results':results}}
        return render_template('soil.html', districts=districts, soil_types=soil_types, seasons=seasons,
                               selected_district=district, selected_soil=soil_type, selected_season=season,
                               results=results, fert_plan=fert_plan, area=area)

    return render_template('soil.html', districts=districts, soil_types=soil_types, seasons=seasons)

# ---------------------------------------------------------------
# Irrigation Advisor
# ---------------------------------------------------------------
@app.route('/irrigation', methods=['GET','POST'])
@login_required
def irrigation():
    crops     = list(CROP_VARIETIES.keys())
    districts = sorted(DISTRICT_COORDS.keys())
    if request.method == 'POST':
        crop     = request.form.get('crop','Rice')
        variety  = request.form.get('variety','Ponni')
        district = request.form.get('district','Madurai')
        method   = request.form.get('method','Canal')
        weather  = get_weather_data(district)
        temp     = weather['temperature']; hum = weather['humidity']
        p_index  = round((temp * 0.6) + ((100 - hum) * 0.4), 2)
        forecast_2d_rain = sum(f['rain'] for f in weather.get('forecast_rain',[])[:2])

        if forecast_2d_rain > 8:
            frequency = 'Skip — rain expected in 48 hours'
            reason    = f'Forecast rain {round(forecast_2d_rain,1)}mm; no irrigation needed.'
        elif p_index > 30:
            frequency = 'Irrigate today'
            reason    = f'High evapotranspiration index ({p_index}). Crop water stress imminent.'
        else:
            frequency = 'Irrigate in 2–3 days'
            reason    = f'Moderate conditions. Monitor soil moisture daily.'

        if current_user.is_authenticated:
            conn = get_db()
            conn.execute('INSERT INTO irrigation_history (user_id,crop,photovapor_index,advice) VALUES (?,?,?,?)',
                         (current_user.id, f"{crop} ({variety})", p_index, reason))
            conn.commit(); conn.close()
            if forecast_2d_rain > 5:
                notify_user(current_user.id,
                            f"Rain in {district} in 48h. Skip irrigation for {crop}.",
                            f"{district}ல் 48 மணி நேரத்தில் மழை எதிர்பார்க்கப்படுகிறது. {crop}க்கு தண்ணீர் பாய்ச்சல் தேவையில்லை.")

        return render_template('irrigation.html', crops=crops, districts=districts,
                               crop_varieties=CROP_VARIETIES,
                               results={'p_index':p_index,'crop':crop,'variety':variety,
                                        'method':method,'frequency':frequency,'reason':reason,'weather':weather})
    return render_template('irrigation.html', crops=crops, districts=districts, crop_varieties=CROP_VARIETIES)

# ---------------------------------------------------------------
# Crop Calendar Page
# ---------------------------------------------------------------
@app.route('/calendar', methods=['GET','POST'])
@login_required
def crop_calendar_page():
    crops     = list(CROP_CALENDAR.keys())
    districts = sorted(DISTRICT_COORDS.keys())
    selected_crop = request.form.get('crop', 'Rice') if request.method=='POST' else 'Rice'
    district      = request.form.get('district', current_user.district or 'Madurai')
    season_pref   = request.form.get('season','Auto')

    weather = get_weather_data(district)
    if season_pref == 'Auto':
        s = weather['season']
        season_key = 'Kharif' if 'Kharif' in s else ('Rabi' if 'Rabi' in s else 'Zaid')
    else:
        season_key = season_pref

    cal = CROP_CALENDAR.get(selected_crop, {}).get(season_key)
    if not cal and CROP_CALENDAR.get(selected_crop):
        season_key = list(CROP_CALENDAR[selected_crop].keys())[0]
        cal = CROP_CALENDAR[selected_crop][season_key]

    current_month = datetime.datetime.now().month
    formatted_calendar = []
    if cal:
        sow_m = cal.get('sow', [])
        harv_m = cal.get('harvest', [])
        ops = cal.get('ops', {})
        months_names = {1:'Jan',2:'Feb',3:'Mar',4:'Apr',5:'May',6:'Jun',
                        7:'Jul',8:'Aug',9:'Sep',10:'Oct',11:'Nov',12:'Dec'}

        for m_num, op_desc in ops.items():
            is_current = (m_num == current_month)
            if m_num in sow_m:
                stage = 'Sowing'
                c_class = 'primary'
                w_icon = 'fas fa-cloud-showers-heavy text-primary'
                w_note = 'Rain needed for germination'
            elif m_num in harv_m:
                stage = 'Harvest'
                c_class = 'success'
                w_icon = 'fas fa-sun text-warning'
                w_note = 'Dry weather favorable'
            else:
                stage = 'Growth'
                c_class = 'warning text-dark'
                w_icon = 'fas fa-cloud-sun text-info'
                w_note = 'Moderate irrigation'
            
            formatted_calendar.append({
                'month': months_names.get(m_num, str(m_num)),
                'is_current': is_current,
                'stage': stage,
                'color_class': c_class,
                'actions': [op_desc],
                'weather_class': '',
                'weather_icon': w_icon,
                'weather_note': w_note
            })

    return render_template('calendar.html', crops=crops, districts=districts,
                           selected_crop=selected_crop, season_key=season_key,
                           calendar=formatted_calendar, selected_district=district, current_month=current_month,
                           weather=weather, all_seasons=list(CROP_CALENDAR.get(selected_crop,{}).keys()))

# ---------------------------------------------------------------
# Fertilizer Calculator  (standalone page)
# ---------------------------------------------------------------
@app.route('/fertilizer', methods=['GET','POST'])
@login_required
def fertilizer_calc():
    crops = list(FERTILIZER_RECS.keys())
    plan  = None
    if request.method == 'POST':
        crop  = request.form.get('crop','Rice')
        area  = float(request.form.get('area',1))
        soil_n = request.form.get('soil_n','Medium')
        soil_p = request.form.get('soil_p','Medium')
        soil_k = request.form.get('soil_k','Medium')
        plan   = compute_fertilizer_plan(crop, area, soil_n, soil_p, soil_k)
        plan['crop'] = crop; plan['area'] = area
        conn = get_db()
        conn.execute('INSERT INTO fertilizer_plans (user_id,crop,area,soil_type,plan_json) VALUES (?,?,?,?,?)',
                     (current_user.id, crop, area, f"N:{soil_n}/P:{soil_p}/K:{soil_k}", json.dumps(plan)))
        conn.commit(); conn.close()
    return render_template('fertilizer.html', crops=crops, plan=plan,
                           nutrient_levels=['Low','Medium','High'])

# ---------------------------------------------------------------
# Farm Diary
# ---------------------------------------------------------------
@app.route('/diary', methods=['GET','POST'])
@login_required
def farm_diary():
    conn = get_db()
    if request.method == 'POST':
        conn.execute('INSERT INTO farm_diary (user_id,entry_date,crop,activity,notes,cost) VALUES (?,?,?,?,?,?)',
                     (current_user.id,
                      request.form.get('entry_date', datetime.date.today().isoformat()),
                      request.form.get('crop',''),
                      request.form.get('activity',''),
                      request.form.get('notes',''),
                      float(request.form.get('cost',0) or 0)))
        conn.commit()
        flash('Farm diary entry saved!')

    entries = conn.execute('SELECT * FROM farm_diary WHERE user_id=? ORDER BY entry_date DESC LIMIT 50', (current_user.id,)).fetchall()
    total_cost = conn.execute('SELECT SUM(cost) FROM farm_diary WHERE user_id=?', (current_user.id,)).fetchone()[0] or 0
    conn.close()
    crops = list(CROP_VARIETIES.keys())
    activities = ['Land Preparation','Sowing','Transplanting','Fertilizing','Irrigation',
                  'Pest Control','Weeding','Harvesting','Storage','Selling','Other']
    return render_template('diary.html', entries=entries, crops=crops,
                           activities=activities, total_cost=round(total_cost,2))

# ---------------------------------------------------------------
# Schemes
# ---------------------------------------------------------------
@app.route('/schemes')
@login_required
def schemes():
    conn = get_db()
    all_schemes = conn.execute('SELECT * FROM schemes WHERE active=1 ORDER BY deadline ASC').fetchall()
    conn.close()
    today = datetime.date.today()
    enriched = []
    for s in all_schemes:
        dl = datetime.datetime.strptime(s['deadline'], '%Y-%m-%d').date()
        days_left = (dl - today).days
        enriched.append(dict(s) | {'days_left': days_left})
    return render_template('schemes.html', schemes=enriched)

# ---------------------------------------------------------------
# Profile / Settings
# ---------------------------------------------------------------
@app.route('/profile', methods=['GET','POST'])
@login_required
def profile():
    if request.method == 'POST':
        phone    = request.form.get('phone','')
        district = request.form.get('district','')
        lang     = request.form.get('language','en')
        sms_on   = 1 if request.form.get('sms_alerts') else 0
        wa_on    = 1 if request.form.get('whatsapp_alerts') else 0
        conn = get_db()
        conn.execute('UPDATE users SET phone=?,district=?,language=?,sms_alerts=?,whatsapp_alerts=? WHERE user_id=?',
                     (phone, district, lang, sms_on, wa_on, current_user.id))
        conn.commit(); conn.close()
        flash('Profile updated!')
        return redirect(url_for('profile'))
    conn = get_db()
    user = conn.execute('SELECT * FROM users WHERE user_id=?', (current_user.id,)).fetchone()
    conn.close()
    return render_template('profile.html', user=user, districts=sorted(DISTRICT_COORDS.keys()))

# ---------------------------------------------------------------
# API endpoints
# ---------------------------------------------------------------
@app.route('/api/weather/<district>')
def api_weather(district):
    return jsonify(get_weather_data(district))

@app.route('/api/price/live')
def api_price_live():
    crop     = request.args.get('crop','Rice')
    district = request.args.get('district','Chennai')
    return jsonify({'crop':crop,'district':district,'price':get_live_price(crop,district),
                    'unit':'INR/kg','timestamp':datetime.datetime.now().isoformat()})

@app.route('/api/price/mandi_table')
def api_mandi_table():
    crop = request.args.get('crop','Rice')
    return jsonify({'crop':crop,'table':get_mandi_price_table(crop, sorted(DISTRICT_COORDS.keys())),
                    'timestamp':datetime.datetime.now().isoformat()})

@app.route('/api/calendar/<crop>/<season>')
def api_calendar(crop, season):
    cal = CROP_CALENDAR.get(crop,{}).get(season,{})
    return jsonify(cal)

@app.route('/api/fertilizer', methods=['POST'])
@login_required
def api_fertilizer():
    d = request.json
    plan = compute_fertilizer_plan(d.get('crop','Rice'), float(d.get('area',1)),
                                   d.get('soil_n','Medium'), d.get('soil_p','Medium'), d.get('soil_k','Medium'))
    return jsonify(plan)

@app.route('/api/pest_risk', methods=['POST'])
@login_required
def api_pest_risk():
    d    = request.json
    crop = d.get('crop','Rice')
    dist = d.get('district','Madurai')
    weather = get_weather_data(dist)
    return jsonify({'alerts': assess_pest_risk(crop, weather)})

@app.route('/api/chat', methods=['POST'])
def chatbot_api():
    data     = request.json
    user_msg = data.get('message','').lower()
    ctx      = session.get('context',{})
    response = "I can help with crops, prices, irrigation, soil, calendar, and fertilizer. Ask me anything!"
    c_type   = ctx.get('type','')
    c_data   = ctx.get('data',{})
    if 'hello' in user_msg or 'hi' in user_msg:
        response = "வணக்கம் / Hello! I am your AgroSmart assistant. How can I help?"
    elif 'price' in user_msg:
        response = "Check real mandi prices on the 'Price Prediction' page."
    elif 'pest' in user_msg or 'bug' in user_msg or 'disease' in user_msg:
        response = "Pest risk is assessed automatically when you run a Crop Recommendation. Check your Dashboard for alerts."
    elif 'calendar' in user_msg or 'sow' in user_msg or 'harvest' in user_msg:
        response = "Visit the Crop Calendar page for month-by-month sowing and harvest schedule."
    elif 'fertilizer' in user_msg or 'urea' in user_msg:
        response = "Use the Fertilizer Calculator to get district-specific NPK recommendations."
    elif 'scheme' in user_msg or 'subsidy' in user_msg:
        response = "Go to the Schemes page for active government schemes and deadlines."
    elif 'diary' in user_msg or 'log' in user_msg:
        response = "Use the Farm Diary to track your daily activities, costs and harvests."
    elif c_type == 'crop' and ('why' in user_msg or 'reason' in user_msg):
        response = f"{c_data.get('prediction','Crop')} recommended for {c_data.get('soil_type','your soil')} (pH {c_data.get('ph','')}) and current weather."
    return jsonify({'response': response})

@app.route('/api/push/register', methods=['POST'])
@login_required
def push_register():
    token = request.json.get('token')
    if not token: return jsonify({'error':'no token'}), 400
    conn = get_db()
    conn.execute("UPDATE users SET fcm_token=? WHERE user_id=?", (token, current_user.id))
    conn.commit(); conn.close()
    return jsonify({'status':'registered'})

@app.route('/api/alerts/read/<int:alert_id>', methods=['POST'])
@login_required
def mark_alert_read(alert_id):
    conn = get_db()
    conn.execute('UPDATE farmer_alerts SET is_read=1 WHERE id=? AND user_id=?', (alert_id, current_user.id))
    conn.commit(); conn.close()
    return jsonify({'status':'ok'})

# ---------------------------------------------------------------
# Startup
# ---------------------------------------------------------------
if __name__ == '__main__':
    run_migrations()
    init_scheme_db(DB_PATH)
    app.run(debug=True, port=5042)
