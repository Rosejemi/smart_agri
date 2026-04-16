import pandas as pd
import numpy as np
import joblib
from sklearn.ensemble import RandomForestRegressor
from sklearn.preprocessing import LabelEncoder
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error
import os

# 1. Define Constants
CROPS = ['Rice', 'Maize', 'Cotton', 'Wheat', 'Sugarcane', 'Millets', 'Tomato', 'Chilli', 'Onion', 'Potato']
DISTRICTS = ['Ariyalur', 'Chengalpattu', 'Chennai', 'Coimbatore', 'Cuddalore', 'Dharmapuri', 'Dindigul', 
             'Erode', 'Kallakurichi', 'Kancheepuram', 'Karur', 'Krishnagiri', 'Madurai', 'Nagapattinam', 
             'Namakkal', 'Nilgiris', 'Perambalur', 'Pudukkottai', 'Ramanathapuram', 'Ranipet', 'Salem', 
             'Sivaganga', 'Tenkasi', 'Thanjavur', 'Theni', 'Thoothukudi', 'Tiruchirappalli', 'Tirunelveli', 
             'Tirupathur', 'Tiruppur', 'Tiruvallur', 'Tiruvannamalai', 'Tiruvarur', 'Vellore', 'Viluppuram', 
             'Virudhunagar']
SEASONS = ['Kharif', 'Rabi', 'Zaid']

# 2. Generate Synthetic Historical Data (simulating 'Mandi' data)
data = []

# Base prices (approx avg per kg)
base_price = {
    'Rice': 40, 'Maize': 25, 'Cotton': 60, 'Wheat': 35, 'Sugarcane': 4, 
    'Millets': 30, 'Tomato': 20, 'Chilli': 80, 'Onion': 25, 'Potato': 30
}

# Seasonality: High supply (Harvest) -> Low Price. Off-season -> High Price.
# Rice: Harvest in Jan (Rabi/Late Kharif) -> Low price. 
# Tomato: Highly volatile.
month_effect = {
    'Rice': {1: 0.9, 2: 1.0, 3: 1.0, 4: 1.1, 5: 1.2, 6: 1.2, 7: 1.1, 8: 1.0, 9: 1.0, 10: 0.9, 11: 0.9, 12: 0.9}, # Kharif harvest late year
    'Tomato': {1: 1.0, 2: 0.8, 3: 0.7, 4: 1.2, 5: 1.5, 6: 1.8, 7: 1.5, 8: 1.0, 9: 0.8, 10: 1.2, 11: 1.5, 12: 1.2}, # Summer peaks
    # Generic for others
}

for _ in range(5000):
    crop = np.random.choice(CROPS)
    district = np.random.choice(DISTRICTS)
    month = np.random.randint(1, 13)
    
    # Determine Season
    if month in [6, 7, 8, 9, 10]: season = 'Kharif'
    elif month in [11, 12, 1, 2]: season = 'Rabi'
    else: season = 'Zaid'
    
    # Random Rainfall (mm) based on season
    if season == 'Kharif': rainfall = np.random.uniform(100, 300)
    elif season == 'Rabi': rainfall = np.random.uniform(50, 150)
    else: rainfall = np.random.uniform(0, 50)
    
    # Yield Factor (Inverse to Price)
    # High rainfall in Zaid (unusual) -> Crop loss -> Low Yield -> High Price
    yield_est = 'Medium'
    if season == 'Kharif' and rainfall > 250: yield_est = 'High' # Good rain
    if season == 'Kharif' and rainfall < 100: yield_est = 'Low' # Drought
    if season == 'Zaid' and rainfall > 100: yield_est = 'Low' # Unseasonal rain damages crop
    
    # Base Calculation
    price = base_price.get(crop, 30)
    
    # Apply Month Effect (Seasonality)
    if crop in month_effect:
        price *= month_effect[crop].get(month, 1.0)
    else:
        # Generic seasonality
        if season == 'Kharif' and month in [10, 11]: price *= 0.85 # Harvest
        elif season == 'Rabi' and month in [2, 3]: price *= 0.9 # Harvest
        else: price *= 1.1 # Off season
        
    # Apply Yield Effect (Supply Demand)
    if yield_est == 'Low': price *= 1.4 # Scarcity
    elif yield_est == 'High': price *= 0.8 # Surplus
    
    # Apply Rainfall/Weather shock
    if rainfall > 280: price *= 1.2 # Flood damage risk
    
    # Random Market Fluctuation
    price += np.random.uniform(-5, 5)
    
    price = max(1, round(price, 2))
    
    data.append([crop, district, month, season, rainfall, yield_est, price])

df = pd.DataFrame(data, columns=['Crop', 'District', 'Month', 'Season', 'Rainfall', 'Yield_Est', 'Price'])

# 3. Preprocessing
le_crop = LabelEncoder()
le_dist = LabelEncoder()
le_seas = LabelEncoder()
le_yield = LabelEncoder()

# Fit on ALL possible values to avoid Unseen Label errors
le_crop.fit(CROPS)
le_dist.fit(DISTRICTS)
le_seas.fit(SEASONS)
le_yield.fit(['High', 'Medium', 'Low'])

df['Crop'] = le_crop.transform(df['Crop'])
df['District'] = le_dist.transform(df['District'])
df['Season'] = le_seas.transform(df['Season'])
df['Yield_Est'] = le_yield.transform(df['Yield_Est'])

X = df[['Crop', 'District', 'Month', 'Season', 'Rainfall', 'Yield_Est']]
y = df['Price']

# 4. Train Model
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
model = RandomForestRegressor(n_estimators=100, random_state=42)
model.fit(X_train, y_train)

print(f"Model MAE: {mean_absolute_error(y_test, model.predict(X_test))}")

# 5. Save Artifacts
if not os.path.exists('models'):
    os.makedirs('models')

joblib.dump(model, 'models/price_model_v2.pkl')
joblib.dump(le_crop, 'models/le_price_crop.pkl')
joblib.dump(le_dist, 'models/le_price_dist.pkl')
joblib.dump(le_seas, 'models/le_price_seas.pkl')
joblib.dump(le_yield, 'models/le_price_yield.pkl')

print("Price Prediction Model Trained and Saved!")
