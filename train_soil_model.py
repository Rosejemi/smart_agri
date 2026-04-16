import pandas as pd
import joblib
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.preprocessing import LabelEncoder
import os

# Paths
DATA_PATH = r'd:/final year project/data/soil_analysis_data.csv'
MODELS_DIR = r'd:/final year project/models'

if not os.path.exists(MODELS_DIR):
    os.makedirs(MODELS_DIR)

# Load Data
df = pd.read_csv(DATA_PATH)

# Encoders
le_district = LabelEncoder()
le_soil = LabelEncoder()
le_season = LabelEncoder()

df['District_Enc'] = le_district.fit_transform(df['District'])
df['Soil_Type_Enc'] = le_soil.fit_transform(df['Soil_Type'])
df['Season_Enc'] = le_season.fit_transform(df['Season'])

# Features
X = df[['District_Enc', 'Soil_Type_Enc', 'Season_Enc', 'Rainfall', 'Temperature']]

# Targets
y_ph = df['pH']
y_n = df['Nitrogen']
y_p = df['Phosphorus']
y_k = df['Potassium']
y_oc = df['Organic_Carbon']

# Train Models
print("Training pH Model...")
model_ph = RandomForestRegressor(n_estimators=100, random_state=42)
model_ph.fit(X, y_ph)

print("Training Nitrogen Model...")
model_n = RandomForestClassifier(n_estimators=100, random_state=42)
model_n.fit(X, y_n)

print("Training Phosphorus Model...")
model_p = RandomForestClassifier(n_estimators=100, random_state=42)
model_p.fit(X, y_p)

print("Training Potassium Model...")
model_k = RandomForestClassifier(n_estimators=100, random_state=42)
model_k.fit(X, y_k)

print("Training Organic Carbon Model...")
model_oc = RandomForestClassifier(n_estimators=100, random_state=42)
model_oc.fit(X, y_oc)

# Save Everything
joblib.dump(model_ph, os.path.join(MODELS_DIR, 'soil_ph_model.pkl'))
joblib.dump(model_n, os.path.join(MODELS_DIR, 'soil_n_model.pkl'))
joblib.dump(model_p, os.path.join(MODELS_DIR, 'soil_p_model.pkl'))
joblib.dump(model_k, os.path.join(MODELS_DIR, 'soil_k_model.pkl'))
joblib.dump(model_oc, os.path.join(MODELS_DIR, 'soil_oc_model.pkl'))

# Save Encoders
joblib.dump(le_district, os.path.join(MODELS_DIR, 'le_district.pkl'))
joblib.dump(le_soil, os.path.join(MODELS_DIR, 'le_soil.pkl'))
joblib.dump(le_season, os.path.join(MODELS_DIR, 'le_season.pkl'))

print("All models and encoders saved successfully.")
