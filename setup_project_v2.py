import os
import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
import joblib
import sqlite3
from werkzeug.security import generate_password_hash

# Define paths
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(BASE_DIR, 'models')
DATA_DIR = os.path.join(BASE_DIR, 'data')
STATIC_DIR = os.path.join(BASE_DIR, 'static')
TEMPLATES_DIR = os.path.join(BASE_DIR, 'templates')
DB_PATH = os.path.join(BASE_DIR, 'agrosmart.db')

# Create directories
for directory in [MODELS_DIR, DATA_DIR, os.path.join(STATIC_DIR, 'css'), os.path.join(STATIC_DIR, 'js'), TEMPLATES_DIR]:
    os.makedirs(directory, exist_ok=True)
    print(f"Created directory: {directory}")

# ---------------------------------------------------------
# 1. Database Setup (SQLite)
# ---------------------------------------------------------
conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

# Users Table
cursor.execute('''
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    role TEXT DEFAULT 'user'
)
''')

# Crop History
cursor.execute('''
CREATE TABLE IF NOT EXISTS crop_history (
    rec_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    location TEXT,
    predicted_crop TEXT,
    date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(user_id) REFERENCES users(user_id)
)
''')

# Irrigation History (with Photovapor)
cursor.execute('''
CREATE TABLE IF NOT EXISTS irrigation_history (
    irr_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    crop TEXT,
    photovapor_index REAL,
    advice TEXT,
    date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(user_id) REFERENCES users(user_id)
)
''')

# Price Prediction History
cursor.execute('''
CREATE TABLE IF NOT EXISTS price_history (
    price_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    crop TEXT,
    location TEXT,
    predicted_price REAL,
    date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(user_id) REFERENCES users(user_id)
)
''')

conn.commit()
conn.close()
print(f"Database initialized at {DB_PATH}")

# ---------------------------------------------------------
# 2. Train Price Prediction Model (New for 2.0)
# ---------------------------------------------------------
# Features: Crop(Encoded), Month (Seasonality), Rainfall
def train_price_model():
    data = []
    crops = ['Rice', 'Maize', 'Cotton', 'Wheat', 'Sugarcane', 'Millets']
    
    for _ in range(1000):
        crop = np.random.choice(crops)
        month = np.random.randint(1, 13)
        rainfall = np.random.uniform(50, 300)
        
        # Base price logic
        base_price = {
            'Rice': 40, 'Maize': 25, 'Cotton': 60, 
            'Wheat': 30, 'Sugarcane': 3, 'Millets': 50
        }[crop]
        
        price = base_price * (1 + (np.random.random() - 0.5) * 0.2) # +/- 10%
        if month in [10, 11, 12]: price *= 1.1 # Higher in certain seasons
        
        data.append([crop, month, rainfall, price])
        
    df = pd.DataFrame(data, columns=['Crop', 'Month', 'Rainfall', 'Price'])
    
    # Encoder
    crop_encoded_map = {c: i for i, c in enumerate(crops)}
    df['Crop_Encoded'] = df['Crop'].map(crop_encoded_map)
    
    X = df[['Crop_Encoded', 'Month', 'Rainfall']]
    y = df['Price']
    
    model = RandomForestRegressor(n_estimators=50, random_state=42)
    model.fit(X, y)
    
    joblib.dump(model, os.path.join(MODELS_DIR, 'price_model.pkl'))
    joblib.dump(crop_encoded_map, os.path.join(MODELS_DIR, 'price_crop_encoder.pkl'))
    print("Price Prediction Model Trained.")

train_price_model()

# ---------------------------------------------------------
# 3. Existing Models (Ensure they exist)
# ---------------------------------------------------------
# Re-running the crop/yield model training from previous version for completeness
# (Simplified version of previous setup)
def train_crop_models():
    # Crop Model
    crops = ['Rice', 'Maize', 'Cotton', 'Wheat', 'Sugarcane', 'Millets']
    data = []
    for _ in range(500):
        crop = np.random.choice(crops)
        # Simplify params for quick setup
        soil = np.random.randint(0, 5) # Encoded
        ph = np.random.uniform(5.5, 8.5)
        temp = np.random.uniform(20, 35)
        rain = np.random.uniform(50, 200)
        humid = np.random.uniform(40, 90)
        data.append([soil, ph, temp, rain, humid, crop])
    
    df = pd.DataFrame(data, columns=['Soil', 'pH', 'Temp', 'Rain', 'Humid', 'Crop'])
    X = df.drop('Crop', axis=1)
    y = df['Crop']
    
    model = RandomForestClassifier(n_estimators=20)
    model.fit(X, y)
    joblib.dump(model, os.path.join(MODELS_DIR, 'crop_model.pkl'))
    
    # Soil Encoder
    soil_map = {'Alluvial': 0, 'Red Soil': 1, 'Black Soil': 2, 'Clay': 3, 'Loamy': 4}
    joblib.dump(soil_map, os.path.join(MODELS_DIR, 'soil_encoder.pkl'))
    
    print("Crop Models Refreshed.")

train_crop_models()

print("AgroSmart 2.0 Setup Complete!")
