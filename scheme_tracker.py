import sqlite3
import datetime
import requests
import random
from bs4 import BeautifulSoup
import re

# Mock Data with Tamil translations
MOCKED_SCHEMES = [
    {
        "name": "Micro-Irrigation Subsidy",
        "name_ta": "நுண்ணீர் பாசன மானியம்",
        "benefits": "100% Subsidy for Small/Marginal Farmers, 75% for others",
        "benefits_ta": "சிறு/குறு விவசாயிகளுக்கு 100% மானியம், மற்றவர்களுக்கு 75%",
        "deadline": (datetime.date.today() + datetime.timedelta(days=3)).strftime('%Y-%m-%d'),
        "district": "Coimbatore",
        "crop": "All",
        "link": "https://tnhorticulture.tn.gov.in/",
        "active": 1
    },
    {
        "name": "PM-Kisan Samman Nidhi",
        "name_ta": "பிஎம் கிசான் திட்டம்",
        "benefits": "Rs. 6000 per year income support",
        "benefits_ta": "ஆண்டுக்கு ரூ. 6000 நிதியுதவி",
        "deadline": (datetime.date.today() + datetime.timedelta(days=1)).strftime('%Y-%m-%d'),
        "district": "All",
        "crop": "All",
        "link": "https://pmkisan.gov.in/",
        "active": 1
    },
    {
        "name": "Uzhavar Sandhai Priority Scheme",
        "name_ta": "உழவர் சந்தை முன்னுரிமை திட்டம்",
        "benefits": "Direct stall allocation for vegetable farmers",
        "benefits_ta": "காய்கறி விவசாயிகளுக்கு நேரடி கடை ஒதுக்கீடு",
        "deadline": (datetime.date.today() + datetime.timedelta(days=10)).strftime('%Y-%m-%d'),
        "district": "Madurai",
        "crop": "Vegetables",
        "link": "https://agritech.tnau.ac.in/",
        "active": 1
    },
    {
        "name": "National Mission on Oilseeds (NFSM)",
        "name_ta": "தேசிய எண்ணெய் வித்துக்கள் இயக்கம்",
        "benefits": "50% subsidy on seeds and inputs",
        "benefits_ta": "விதைகள் மற்றும் இடுபொருட்களுக்கு 50% மானியம்",
        "deadline": (datetime.date.today() + datetime.timedelta(days=15)).strftime('%Y-%m-%d'),
        "district": "Tiruvannamalai",
        "crop": "Groundnut",
        "link": "https://nfsm.gov.in/",
        "active": 1
    },
    {
        "name": "Kuruvai Cultivation Package",
        "name_ta": "குறுவை சாகுபடி தொகுப்பு",
        "benefits": "Free fertilizers and urea access",
        "benefits_ta": "இலவச உரம் மற்றும் யூரியா விநியோகம்",
        "deadline": (datetime.date.today() + datetime.timedelta(days=5)).strftime('%Y-%m-%d'),
        "district": "Thanjavur",
        "crop": "Rice",
        "link": "https://www.tn.gov.in/agrisnet/",
        "active": 1
    },
    {
        "name": "PM Fasal Bima Yojana (PMFBY)",
        "name_ta": "பிரதம மந்திரி பயிர் காப்பீட்டு திட்டம்",
        "benefits": "Crop insurance coverage up to 90% of sum insured",
        "benefits_ta": "காப்பீட்டு தொகையில் 90% வரை பயிர் காப்பீடு",
        "deadline": (datetime.date.today() + datetime.timedelta(days=20)).strftime('%Y-%m-%d'),
        "district": "All",
        "crop": "All",
        "link": "https://pmfby.gov.in/",
        "active": 1
    },
    {
        "name": "Solar Pump Scheme (KUSUM)",
        "name_ta": "சூரிய ஆற்றல் பம்ப் திட்டம் (KUSUM)",
        "benefits": "60% subsidy on solar pump installation",
        "benefits_ta": "சூரிய ஆற்றல் பம்ப் நிறுவலில் 60% மானியம்",
        "deadline": (datetime.date.today() + datetime.timedelta(days=30)).strftime('%Y-%m-%d'),
        "district": "All",
        "crop": "All",
        "link": "https://mnre.gov.in/",
        "active": 1
    }
]

def init_scheme_db(db_path):
    """Initialize the schemes and alerts tables."""
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    
    c.execute('''CREATE TABLE IF NOT EXISTS schemes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    name_ta TEXT,
                    benefits TEXT,
                    benefits_ta TEXT,
                    deadline DATE,
                    district TEXT,
                    crop TEXT,
                    link TEXT,
                    active BOOLEAN DEFAULT 1
                )''')

    c.execute('''CREATE TABLE IF NOT EXISTS farmer_alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    message TEXT,
                    message_ta TEXT,
                    is_read BOOLEAN DEFAULT 0,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(user_id) REFERENCES users(user_id)
                )''')
    
    try:
        c.execute('SELECT name_ta FROM schemes LIMIT 1')
    except sqlite3.OperationalError:
        try:
            c.execute('ALTER TABLE schemes ADD COLUMN name_ta TEXT')
            c.execute('ALTER TABLE schemes ADD COLUMN benefits_ta TEXT')
            c.execute('ALTER TABLE farmer_alerts ADD COLUMN message_ta TEXT')
        except:
            pass 

    c.execute('SELECT count(*) FROM schemes')
    if c.fetchone()[0] == 0:
        for scheme in MOCKED_SCHEMES:
            c.execute('''INSERT INTO schemes (name, name_ta, benefits, benefits_ta, deadline, district, crop, link, active)
                         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''', 
                      (scheme['name'], scheme.get('name_ta'), scheme['benefits'], scheme.get('benefits_ta'), 
                       scheme['deadline'], scheme['district'], scheme['crop'], scheme['link'], scheme['active']))
    
    conn.commit()
    conn.close()


def check_and_generate_alerts(db_path, user_id, user_district, user_crops):
    """
    Matches active schemes with user profile and generates in-app alerts.
    Returns new alerts as list of {'en':..., 'ta':...} dicts.
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    
    schemes = c.execute('SELECT * FROM schemes WHERE active = 1').fetchall()
    new_alerts = []
    
    for s in schemes:
        deadline   = datetime.datetime.strptime(s['deadline'], '%Y-%m-%d').date()
        days_left  = (deadline - datetime.date.today()).days
        if days_left < 0:
            continue
            
        is_loc_match  = (s['district'] == 'All' or s['district'] == user_district)
        is_crop_match = (s['crop'] == 'All' or s['crop'] in user_crops)
        
        if is_loc_match and is_crop_match:
            name_ta    = s['name_ta'] if s['name_ta'] else s['name']
            benefits_ta= s['benefits_ta'] if s['benefits_ta'] else s['benefits']
            
            if days_left <= 3:
                msg_en = f"🚨 {s['name']} closes in {days_left} days! {s['benefits']}."
                msg_ta = f"🚨 {name_ta} இன்னும் {days_left} நாட்களில் முடிவடைகிறது! {benefits_ta}."
            else:
                msg_en = f"⚠ New Scheme: {s['name']} available for {s['crop']} in {s['district']}."
                msg_ta = f"⚠ புதிய திட்டம்: {name_ta} - {s['district']}ல் {s['crop']} பயிருக்கு கிடைக்கிறது."
            
            existing = c.execute('SELECT * FROM farmer_alerts WHERE user_id = ? AND message = ?', 
                                 (user_id, msg_en)).fetchone()
            if not existing:
                c.execute('INSERT INTO farmer_alerts (user_id, message, message_ta) VALUES (?, ?, ?)',
                          (user_id, msg_en, msg_ta))
                new_alerts.append({'en': msg_en, 'ta': msg_ta})
    
    conn.commit()
    conn.close()
    return new_alerts


def analyze_scheme_text(text):
    """Regex-based entity extractor for unstructured scheme text."""
    details = {}
    date_match  = re.search(r'\b\d{2}[-/]\d{2}[-/]\d{4}\b', text)
    perc_match  = re.search(r'\b\d{1,3}%', text)
    money_match = re.search(r'(Rs\.|INR)\s?\d+(?:,\d+)*', text)
    if date_match:  details['deadline'] = date_match.group(0)
    if perc_match:  details['subsidy']  = perc_match.group(0)
    if money_match: details['amount']   = money_match.group(0)
    return details


def fetch_external_schemes():
    """Placeholder for web scraping tn.gov.in."""
    return MOCKED_SCHEMES
