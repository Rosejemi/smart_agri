import webview
import threading
import sys
import os

# Import your existing Flask app
from app import app

def start_server():
    # Run Flask in a separate thread so it doesn't block the UI
    app.run(host='127.0.0.1', port=5042, debug=False, use_reloader=False)

if __name__ == '__main__':
    # Start the Flask development server on a background thread
    server_thread = threading.Thread(target=start_server)
    server_thread.daemon = True
    server_thread.start()

    import time
    time.sleep(1.5)

    # Create the Desktop Application Window
    window = webview.create_window(
        title='AgroSmart 2.0 - Precision Agriculture', 
        url='http://127.0.0.1:5042',
        width=1280, 
        height=800,
        resizable=True,
        min_size=(800, 600)
    )
    
    # Start the desktop window
    webview.start()
