import os
import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.model_selection import train_test_split
import joblib
import json

# Define paths
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(BASE_DIR, 'models')
DATA_DIR = os.path.join(BASE_DIR, 'data')
STATIC_DIR = os.path.join(BASE_DIR, 'static')
TEMPLATES_DIR = os.path.join(BASE_DIR, 'templates')

# Create directories
for directory in [MODELS_DIR, DATA_DIR, os.path.join(STATIC_DIR, 'css'), os.path.join(STATIC_DIR, 'js'), TEMPLATES_DIR]:
    os.makedirs(directory, exist_ok=True)
    print(f"Created directory: {directory}")

# ---------------------------------------------------------
# 1. Create Soil Dataset (Mock provided in prompt)
# ---------------------------------------------------------
soil_data = [
    {"District": "Thanjavur", "Soil_Type": "Alluvial", "Avg_pH": 6.5},
    {"District": "Salem", "Soil_Type": "Red Soil", "Avg_pH": 6.8},
    {"District": "Coimbatore", "Soil_Type": "Black Soil", "Avg_pH": 7.2},
    {"District": "Madurai", "Soil_Type": "Red Soil", "Avg_pH": 6.9},
    {"District": "Trichy", "Soil_Type": "Alluvial", "Avg_pH": 6.6},
    {"District": "Tirunelveli", "Soil_Type": "Black Soil", "Avg_pH": 7.1},
    {"District": "Vellore", "Soil_Type": "Loamy", "Avg_pH": 6.0},
    {"District": "Erode", "Soil_Type": "Red Soil", "Avg_pH": 6.7},
    {"District": "Dindigul", "Soil_Type": "Red Soil", "Avg_pH": 6.5},
    {"District": "Kancheepuram", "Soil_Type": "Clay", "Avg_pH": 6.2}
]
soil_df = pd.DataFrame(soil_data)
soil_csv_path = os.path.join(DATA_DIR, 'soil_data.csv')
soil_df.to_csv(soil_csv_path, index=False)
print(f"Created soil dataset at {soil_csv_path}")

# ---------------------------------------------------------
# 2. Train Crop Recommendation Model (Synthetic)
# ---------------------------------------------------------
# Synthetic Data Generation Logic
# Crops: Rice, Maize, Cotton, Wheat, Sugarcane
# Features: N, P, K, Temperature, Humidity, pH, Rainfall
# But prompt simplified inputs: Soil Type (encoded), pH, Temp, Rainfall, Humidity

def generate_crop_data(n_samples=1000):
    data = []
    crops = ['Rice', 'Maize', 'Cotton', 'Wheat', 'Sugarcane', 'Millets']
    
    for _ in range(n_samples):
        crop = np.random.choice(crops)
        
        if crop == 'Rice':
            temp = np.random.uniform(20, 35)
            humid = np.random.uniform(70, 90)
            rain = np.random.uniform(150, 300)
            ph = np.random.uniform(6.0, 7.5)
            soil = np.random.choice(['Alluvial', 'Clay'])
        elif crop == 'Maize':
            temp = np.random.uniform(18, 27)
            humid = np.random.uniform(50, 70)
            rain = np.random.uniform(60, 100)
            ph = np.random.uniform(5.5, 7.0)
            soil = np.random.choice(['Red Soil', 'Loamy'])
        elif crop == 'Cotton':
            temp = np.random.uniform(25, 35)
            humid = np.random.uniform(40, 60)
            rain = np.random.uniform(50, 80)
            ph = np.random.uniform(6.0, 8.0)
            soil = 'Black Soil'
        elif crop == 'Wheat':
            temp = np.random.uniform(15, 25)
            humid = np.random.uniform(50, 70)
            rain = np.random.uniform(40, 80)
            ph = np.random.uniform(6.0, 7.0)
            soil = np.random.choice(['Loamy', 'Alluvial'])
        elif crop == 'Sugarcane':
            temp = np.random.uniform(20, 35)
            humid = np.random.uniform(80, 90)
            rain = np.random.uniform(150, 250)
            ph = np.random.uniform(6.5, 7.5)
            soil = np.random.choice(['Alluvial', 'Black Soil'])
        else: # Millets
            temp = np.random.uniform(25, 35)
            humid = np.random.uniform(30, 50)
            rain = np.random.uniform(40, 60)
            ph = np.random.uniform(5.0, 7.0)
            soil = 'Red Soil'
            
        data.append([soil, ph, temp, rain, humid, crop])
        
    return pd.DataFrame(data, columns=['Soil_Type', 'pH', 'Temperature', 'Rainfall', 'Humidity', 'Crop'])

crop_df = generate_crop_data()

# Preprocessing
# Encode Soil Type
soil_type_map = {'Alluvial': 0, 'Red Soil': 1, 'Black Soil': 2, 'Clay': 3, 'Loamy': 4}
crop_df['Soil_Type_Encoded'] = crop_df['Soil_Type'].map(soil_type_map)

X_crop = crop_df[['Soil_Type_Encoded', 'pH', 'Temperature', 'Rainfall', 'Humidity']]
y_crop = crop_df['Crop']

crop_model = RandomForestClassifier(n_estimators=50, random_state=42)
crop_model.fit(X_crop, y_crop)

joblib.dump(crop_model, os.path.join(MODELS_DIR, 'crop_model.pkl'))
joblib.dump(soil_type_map, os.path.join(MODELS_DIR, 'soil_encoder.pkl'))
print("Trained and saved Crop Recommendation Model")

# ---------------------------------------------------------
# 3. Train Yield Prediction Model
# ---------------------------------------------------------
# Features: Crop (Encoded), Rainfall, Temperature, Area (assume 1 acre for base model or include it)
# Prompt says Inputs: Crop, Area, Climate Data
def generate_yield_data(n_samples=1000):
    data = []
    # Crop encoded map for simplicity in generation
    crop_yield_base = {
        'Rice': 1500, # kg/acre
        'Maize': 2000,
        'Cotton': 800,
        'Wheat': 1200,
        'Sugarcane': 30000,
        'Millets': 1000
    }
    
    for _ in range(n_samples):
        crop = np.random.choice(list(crop_yield_base.keys()))
        area = np.random.uniform(1, 10)
        
        # Add some noise based on weather
        rain_factor = np.random.uniform(0.8, 1.2)
        temp_factor = np.random.uniform(0.9, 1.1)
        
        base_yield = crop_yield_base[crop]
        total_yield = base_yield * area * rain_factor * temp_factor
        
        data.append([crop, area, rain_factor*100, temp_factor*25, total_yield]) # simplified weather cols
        
    return pd.DataFrame(data, columns=['Crop', 'Area', 'Rainfall', 'Temperature', 'Yield'])

yield_df = generate_yield_data()
# Encode Crop
crop_map = {c: i for i, c in enumerate(yield_df['Crop'].unique())}
yield_df['Crop_Encoded'] = yield_df['Crop'].map(crop_map)

X_yield = yield_df[['Crop_Encoded', 'Area', 'Rainfall', 'Temperature']]
y_yield = yield_df['Yield']

yield_model = RandomForestRegressor(n_estimators=50, random_state=42)
yield_model.fit(X_yield, y_yield)

joblib.dump(yield_model, os.path.join(MODELS_DIR, 'yield_model.pkl'))
joblib.dump(crop_map, os.path.join(MODELS_DIR, 'crop_encoder.pkl'))
print("Trained and saved Yield Prediction Model")

# ---------------------------------------------------------
# 4. Market Price Logic (Dictionary based for simplicity as per requirements it uses historical but we simulate)
# ---------------------------------------------------------
market_prices = {
    'Rice': 40, # per kg
    'Maize': 25,
    'Cotton': 60,
    'Wheat': 30,
    'Sugarcane': 3, # per kg (usually per ton but keeping unit consistent)
    'Millets': 50
}
joblib.dump(market_prices, os.path.join(MODELS_DIR, 'market_prices.pkl'))
print("Saved Market Prices")

print("Setup Complete!")
