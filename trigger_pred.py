import requests
try:
    response = requests.post('http://127.0.0.1:5000/price', data={'crop': 'Rice', 'location': 'Coimbatore', 'date': '2025-01-01'})
    print(response.status_code)
except Exception as e:
    print(e)
