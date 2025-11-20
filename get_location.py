
import sys
import requests
import phonenumbers
from PyQt5.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QHBoxLayout,
                             QLabel, QLineEdit, QPushButton, QTextEdit, QWidget,
                             QMessageBox, QProgressBar, QGroupBox)
from PyQt5.QtCore import QThread, pyqtSignal
from PyQt5.QtGui import QFont, QPalette, QColor
import json
import os

class LocationWorker(QThread):
    finished = pyqtSignal(dict)
    error = pyqtSignal(str)
    progress = pyqtSignal(int)

    def __init__(self, phone_number):
        super().__init__()
        self.phone_number = phone_number

    def run(self):
        try:
            self.progress.emit(10)

            # Validate phone number
            try:
                parsed_number = phonenumbers.parse(self.phone_number, None)
                if not phonenumbers.is_valid_number(parsed_number):
                    self.error.emit("Invalid phone number")
                    return

                country_code = parsed_number.country_code
                national_number = parsed_number.national_number
            except Exception:
                self.error.emit("Invalid phone number format")
                return

            self.progress.emit(30)

            # Method 1: Using abstractapi (free tier available)
            result = self.get_location_from_api()
            self.progress.emit(100)
            self.finished.emit(result)

        except Exception as e:
            self.error.emit(str(e))

    def get_location_from_api(self):
        """Get location information using AbstractAPI; if no key, fall back to phonenumbers."""
        api_key = os.getenv('ABSTRACTAPI_API_KEY') or os.getenv('ABSTRACTAPI_KEY')
        if not api_key:
            # Fallback: use local phonenumbers geocoder/carrier for basic info
            try:
                parsed = phonenumbers.parse(self.phone_number, None)
                valid = phonenumbers.is_valid_number(parsed)
                from phonenumbers import geocoder, carrier
                location = geocoder.description_for_number(parsed, "en") or "Unknown"
                carr = carrier.name_for_number(parsed, "en") or "Unknown"
                return {
                    'valid': valid,
                    'country': location,
                    'country_code': phonenumbers.region_code_for_number(parsed) or 'Unknown',
                    'location': location,
                    'carrier': carr,
                    'line_type': 'Unknown',
                    'format': phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.INTERNATIONAL)
                }
            except Exception as e:
                return {
                    'valid': False,
                    'error': f'AbstractAPI key not set and local lookup failed: {e}'
                }

        url = "https://phonevalidation.abstractapi.com/v1/"
        params = {
            'api_key': api_key,
            'phone': self.phone_number
        }

        response = requests.get(url, params=params, timeout=10)

        if response.status_code == 200:
            data = response.json()
            return {
                'valid': data.get('valid', False),
                'country': data.get('country', {}).get('name', 'Unknown'),
                'country_code': data.get('country', {}).get('code', 'Unknown'),
                'location': data.get('location', 'Unknown'),
                'carrier': data.get('carrier', 'Unknown'),
                'line_type': data.get('type', 'Unknown'),
                'format': data.get('format', {}).get('international', 'Unknown')
            }
        else:
            try:
                msg = response.json()
            except Exception:
                msg = response.text
            if response.status_code == 401:
                err = 'Unauthorized (401): invalid or inactive API key'
            elif response.status_code == 429:
                err = 'Rate limit exceeded (429)'
            else:
                err = f'API request failed with status {response.status_code}'
            return {
                'valid': False,
                'country': 'Unknown',
                'country_code': 'Unknown',
                'location': 'Unknown',
                'carrier': 'Unknown',
                'line_type': 'Unknown',
                'format': 'Unknown',
                'error': f'{err} - {msg}'
            }

class EnhancedLocationWorker(LocationWorker):
    def get_location_multiple_sources(self):
        """Try multiple free services to get location info"""
        results = {}

        # Try numverify (free tier available) - set your numverify key if you want to use this
        try:
            api_key = os.getenv('NUMVERIFY_API_KEY') or "YOUR_NUMVERIFY_API_KEY"
            if api_key and api_key != "YOUR_NUMVERIFY_API_KEY":
                url = f"http://apilayer.net/api/validate"
                params = {
                    'access_key': api_key,
                    'number': self.phone_number,
                    'country_code': '',
                    'format': 1
                }
                response = requests.get(url, params=params, timeout=10)
                if response.status_code == 200:
                    data = response.json()
                    if data.get('valid'):
                        results = {
                            'valid': True,
                            'country': data.get('country_name'),
                            'country_code': data.get('country_code'),
                            'location': data.get('location', 'Unknown'),
                            'carrier': data.get('carrier', 'Unknown'),
                            'line_type': data.get('line_type', 'Unknown'),
                            'format': data.get('international_format'),
                            'source': 'numverify'
                        }
                        return results
        except Exception:
            pass

        # Fallback: Basic country detection using phonenumbers
        try:
            parsed = phonenumbers.parse(self.phone_number, None)
            region = phonenumbers.region_code_for_number(parsed)
            from phonenumbers import geocoder
            location = geocoder.description_for_number(parsed, "en")

            results = {
                'valid': True,
                'country': location,
                'country_code': region,
                'location': 'Basic location only',
                'carrier': 'Not available',
                'line_type': 'Mobile/Landline',
                'format': phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.INTERNATIONAL),
                'source': 'phonenumbers library',
                'note': 'Limited information available'
            }
            return results
        except Exception:
            pass

        return {'valid': False, 'error': 'Could not retrieve information from any source'}

class PhoneLocationApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.initUI()

    def initUI(self):
        self.setWindowTitle('Mobile Number Location Finder')
        self.setGeometry(100, 100, 600, 500)
        self.setMinimumSize(500, 400)

        # Central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # Main layout
        layout = QVBoxLayout()
        central_widget.setLayout(layout)

        # Title
        title = QLabel('Mobile Number Location Finder')
        title.setFont(QFont('Arial', 16, QFont.Bold))
        title.setStyleSheet('color: #2c3e50; margin: 10px;')
        layout.addWidget(title)

        # Input group
        input_group = QGroupBox("Enter Mobile Number")
        input_layout = QVBoxLayout()

        # Phone number input
        phone_layout = QHBoxLayout()
        phone_label = QLabel('Phone Number:')
        phone_label.setFont(QFont('Arial', 10))
        self.phone_input = QLineEdit()
        self.phone_input.setPlaceholderText('e.g., +14155552671 or +919876543210')
        self.phone_input.setFont(QFont('Arial', 10))
        phone_layout.addWidget(phone_label)
        phone_layout.addWidget(self.phone_input)
        input_layout.addLayout(phone_layout)

        # Format examples
        examples_label = QLabel('Examples: +1 (415) 555-2671, +91 98765 43210')
        examples_label.setFont(QFont('Arial', 8))
        examples_label.setStyleSheet('color: gray;')
        input_layout.addWidget(examples_label)

        input_group.setLayout(input_layout)
        layout.addWidget(input_group)

        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        # Buttons
        button_layout = QHBoxLayout()
        self.search_btn = QPushButton('Find Location')
        self.search_btn.setFont(QFont('Arial', 10, QFont.Bold))
        self.search_btn.setStyleSheet('''
            QPushButton {
                background-color: #3498db;
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #2980b9;
            }
            QPushButton:disabled {
                background-color: #bdc3c7;
            }
        ''')
        self.search_btn.clicked.connect(self.find_location)

        self.clear_btn = QPushButton('Clear')
        self.clear_btn.setFont(QFont('Arial', 10))
        self.clear_btn.clicked.connect(self.clear_fields)

        button_layout.addWidget(self.search_btn)
        button_layout.addWidget(self.clear_btn)
        layout.addLayout(button_layout)

        # Results group
        results_group = QGroupBox("Location Information")
        results_layout = QVBoxLayout()

        self.results_text = QTextEdit()
        self.results_text.setFont(QFont('Arial', 10))
        self.results_text.setReadOnly(True)
        self.results_text.setStyleSheet('background-color: #f8f9fa; padding: 10px;')
        results_layout.addWidget(self.results_text)

        results_group.setLayout(results_layout)
        layout.addWidget(results_group)

        # Status bar
        self.status_label = QLabel('Ready')
        self.status_label.setStyleSheet('color: #7f8c8d; padding: 5px;')
        layout.addWidget(self.status_label)

        # Connect signals
        self.phone_input.returnPressed.connect(self.find_location)

    def find_location(self):
        phone_number = self.phone_input.text().strip()

        if not phone_number:
            QMessageBox.warning(self, 'Input Error', 'Please enter a phone number')
            return

        self.search_btn.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.status_label.setText('Searching...')

        # Start worker thread
        self.worker = LocationWorker(phone_number)
        self.worker.finished.connect(self.on_search_complete)
        self.worker.error.connect(self.on_search_error)
        self.worker.progress.connect(self.progress_bar.setValue)
        self.worker.start()

    def on_search_complete(self, result):
        self.search_btn.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.status_label.setText('Search completed')

        # Display results
        if result.get('valid', False):
            output = f"""
📱 PHONE NUMBER INFORMATION 📱

✅ Number: {result.get('format', 'N/A')}
✅ Valid: Yes

📍 LOCATION DETAILS:
   • Country: {result.get('country', 'N/A')}
   • Country Code: {result.get('country_code', 'N/A')}
   • Location: {result.get('location', 'N/A')}

📞 CARRIER INFORMATION:
   • Carrier: {result.get('carrier', 'N/A')}
   • Line Type: {result.get('line_type', 'N/A')}

Note: This information is approximate and may not be precise.
            """
        else:
            output = f"""
❌ SEARCH RESULTS ❌

The phone number appears to be invalid or 
we couldn't retrieve location information.

Details:
• Number: {self.phone_input.text()}
• Valid: No
• Error: {result.get('error', 'Unable to retrieve information')}

Possible reasons:
• Invalid phone number format
• Number not in service
• API service unavailable
• Number from restricted region
            """

        self.results_text.setText(output)

    def on_search_error(self, error_message):
        self.search_btn.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.status_label.setText('Search failed')

        QMessageBox.critical(self, 'Search Error', f'An error occurred:\n{error_message}')

    def clear_fields(self):
        self.phone_input.clear()
        self.results_text.clear()
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)
        self.status_label.setText('Ready')

def main():
    app = QApplication(sys.argv)

    # Set application style
    app.setStyle('Fusion')

    window = PhoneLocationApp()
    window.show()

    sys.exit(app.exec_())

if __name__ == '__main__':
    main()

# REM for current CMD session:
# set ABSTRACTAPI_API_KEY=YOUR_KEY
# REM Or persistent (requires new terminal / app restart):
# setx ABSTRACTAPI_API_KEY "YOUR_KEY"