# AgroSmart - Climate Smart Farming System

## Project Overview
AgroSmart is a Machine Learning-based web application that provides real-time crop recommendations, yield predictions, and profit estimates based on location-specific soil data and live weather conditions.

## Features
- **Crop Recommendation**: Suggests the best crop using Random Forest Classification.
- **Yield Prediction**: Estimates potential yield in kg/acre.
- **Live Weather Integration**: Simulates real-time weather data (Temperature, Rainfall, Humidity).
- **Profit Estimation**: Calculates expected profit based on market prices.
- **AI Chatbot**: A simple rule-based assistant for farming queries.

## Setup Instructions

1.  **Install Dependencies**:
    ```bash
    pip install -r requirements.txt
    ```

2.  **Initialize Data & Models**:
    (This has already been done, but if you reset the project)
    ```bash
    python setup_project.py
    ```

3.  **Run the Application**:
    ```bash
    python app.py
    ```

4.  **Access the App**:
    Open your browser and go to `http://127.0.0.1:5000/`

## Project Structure
- `app.py`: Main Flask server.
- `setup_project.py`: Script to generate synthetic data and train ML models.
- `models/`: Stores trained `.pkl` models.
- `data/`: Stores `soil_data.csv`.
- `templates/`: HTML files.
- `static/`: CSS and assets.
