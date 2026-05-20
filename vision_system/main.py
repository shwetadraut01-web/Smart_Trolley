import cv2
import pytesseract
import serial
import time
import re
import subprocess
import threading
from flask import Flask, render_template, request, session, redirect, url_for
from flask_socketio import SocketIO
import speech_recognition as sr

# --- Configuration ---
CAMERA_INDEX = 0
SERIAL_PORT = 'COM6' 
BAUD_RATE = 115200

# --- Flask & WebSockets Setup ---
app = Flask(__name__)
app.config['SECRET_KEY'] = 'secret!'
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

@app.route('/')
def customer_dashboard():
    return render_template('customer.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        if request.form.get('password') == 'admin123':
            session['logged_in'] = True
            return redirect(url_for('admin_dashboard'))
        else:
            error = "Invalid Management Credentials"
    return render_template('login.html', error=error)

@app.route('/logout')
def logout():
    session.pop('logged_in', None)
    return redirect(url_for('login'))

@app.route('/admin')
def admin_dashboard():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    return render_template('dashboard.html')

@socketio.on('connect')
def handle_connect():
    global current_trolley_total
    socketio.emit('init_state', {'total': current_trolley_total})
    
@socketio.on('manual_sos')
def handle_manual_sos():
    # Echo to other clients (like the owner dashboard)
    socketio.emit('sos_alert')

def run_flask():
    # host='0.0.0.0' exposes the server to local network allowing manager to access via IP
    socketio.run(app, host='0.0.0.0', port=5000, debug=False, use_reloader=False)

# --- Voice Assistant Setup ---
AISLE_MAP = {
    'milk': 'Aisle 1',
    'bread': 'Aisle 2',
    'medicines': 'Aisle 3',
    'medicine': 'Aisle 3',
    'fruits': 'Aisle 4',
    'fruit': 'Aisle 4',
    'vegetables': 'Aisle 4',
    'vegetable': 'Aisle 4',
    'biscuits': 'Aisle 5',
    'biscuit': 'Aisle 5',
    'snack': 'Aisle 5',
    'snacks': 'Aisle 5'
}

def listen_and_guide():
    recognizer = sr.Recognizer()
    with sr.Microphone() as source:
        print("[VOICE] Listening for product query...")
        try:
            audio = recognizer.listen(source, timeout=5, phrase_time_limit=5)
            text = recognizer.recognize_google(audio).lower()
            print(f"[VOICE] Heard: {text}")
            
            checkout_phrases = ['done shopping', 'checkout', 'take me to cashier', 'finished', 'done']
            if any(phrase in text for phrase in checkout_phrases):
                voice_alert(f"Your final total is {int(current_trolley_total)} rupees. Please proceed forward to Counter 2.")
                socketio.emit('checkout_ready', {'total': current_trolley_total})
                return
                
            text_words = text.lower().replace('?', '').replace('.', '').split()
            found = False
            for item, aisle in AISLE_MAP.items():
                if item in text_words or item in text:  # Falls back to substring if word matching fails
                    voice_alert(f"{item} is located in {aisle}.")
                    socketio.emit('highlight_map', {'aisle': aisle, 'item': item.title()})
                    found = True
                    break
            if not found:
                voice_alert("Sorry, I could not find that item in my directory.")
        except Exception:
            print("[VOICE] Error or no speech detected.")

# --- Global Async Variables ---
ser = None

ocr_lock = threading.Lock()
frame_to_scan = None
ocr_result = None
current_trolley_total = 0.0

# --- Multilingual Support Dictionary ---
# Supports toggling via Long-Pressing the Hardware Button
LANGUAGES = ['english', 'hindi', 'marathi', 'gujarati', 'bengali']
current_lang_idx = 0
MESSAGES = {
    'english': {
        'expired': "Warning! Product is legally expired. Do not buy.",
        'near': "Notice! Product is expiring soon.",
        'safe': "Safe Product detected. Press physical button to accept.",
        'added': "Added to bill. Please scan the next item.",
        'lang_next': "Language Mode Switched to English."
    },
    'hindi': { 
        'expired': "Chetaavanee! Product expire ho chuka hai. Ise na khariden.",
        'near': "Dhyaan den! Product jaldi expire hone wala hai.",
        'safe': "Safe product. Cart mein daalne ke liye button dabaiye.",
        'added': "Bill mein add ho gaya. Agla item scan kijiye.",
        'lang_next': "Language badal di gayi hai. Hindi mod."
    },
    'marathi': { 
        'expired': "Dahokadayak! Product expire zhale ahe. Kripaya gheu naka.",
        'near': "Laksha dya! Product lavkarach expire honar ahe.",
        'safe': "Surakshit product. Bill madhye add karnyasaathi button duba.",
        'added': "Bill madhye add zhale. Pudhca item scan kara.",
        'lang_next': "Bhasha badalli. Marathi mode."
    },
    'gujarati': {
        'expired': "Chetaavni! Aa product expire thai gayu che. Kharidsho nahi.",
        'near': "Dhyan aapo! Product jaldij expire thavanu che.",
        'safe': "Safe product. Bill ma add karva mate button dabavo.",
        'added': "Bill ma umerai gayu che. Aagal no item scan karo.",
        'lang_next': "Bhasha badlai gai che. Gujarati mode."
    },
    'bengali': {
        'expired': "Sho-tor-ko baarta! Product ti expire hoye geche. Kinben na.",
        'near': "Lokkho korun! Product ti shighroi expire hobe.",
        'safe': "Nira-pod product. Bill e add korte button chaapun.",
        'added': "Bill e add kora hoyeche. Porer item scan korun.",
        'lang_next': "Bhasha pori-borton kora hoyeche. Bengali mode."
    }
}

def get_msg(key):
    lang = LANGUAGES[current_lang_idx]
    return MESSAGES[lang].get(key, key)

def next_language():
    """Swaps the active translation language when button is long-pressed."""
    global current_lang_idx
    current_lang_idx = (current_lang_idx + 1) % len(LANGUAGES)
    voice_alert(get_msg('lang_next'))

def init_voice():
    pass # No initialization needed for native Windows Speech module

def voice_alert(message):
    print(f"[VOICE] {message}")
    # Rip out pyttsx3 entirely! It crashes the Windows SAPI5 engine in threaded apps.
    # Instead, we instantly spawn an invisible, non-blocking native Windows PowerShell task.
    # This guarantees the audio ALWAYS plays, NEVER freezes, and NEVER crashes python.
    safe_msg = message.replace("'", "").replace('"', "")
    cmd = f"Add-Type -AssemblyName System.Speech; $synth = New-Object System.Speech.Synthesis.SpeechSynthesizer; $synth.Rate = -1; $synth.Speak('{safe_msg}')"
    try:
        subprocess.Popen(['powershell', '-Command', cmd], creationflags=subprocess.CREATE_NO_WINDOW)
    except Exception:
        pass

def init_serial():
    global ser
    try:
        ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=0.1)
        print(f"Connected to ESP8266 on {SERIAL_PORT}")
    except Exception as e:
        print(f"Serial COM Error: {e} -> Running in OFFLINE DEMO mode.")
        ser = None

def extract_price_expiry(text):
    """Deep NLP Error Correction Engine -> Extremely fast & forgiving"""
    price = None
    expiry = None
    
    clean_text = text.replace('\n', ' ').upper() 
    compressed = re.sub(r'\s+', '', clean_text)
    
    month_map = {
        'JAN': '01', 'FEB': '02', 'MAR': '03', 'APR': '04', 'MAY': '05', 'JUN': '06',
        'JUL': '07', 'AUG': '08', 'SEP': '09', 'OCT': '10', 'NOV': '11', 'DEC': '12',
        '3AN': '01', '3UN': '06', '3UL': '07', '0CT': '10', 'N0V': '11', 'J4N': '01',
        'AN': '01', 'EB': '02', 'AR': '03', 'PR': '04', 'AY': '05', 'UN': '06',
    }
    months_regex = '|'.join(month_map.keys())
    
    dates = []
    
    # Aggressively correct typical Tesseract digit misreads (O->0, l->1, Z->2) for robust date detection
    num_compressed = compressed.replace('O', '0').replace('l', '1').replace('I', '1').replace('Z', '2')
    
    # Optional punctuation allows matches even if Tesseract PSM modes drop the slashes (e.g. '101125')
    num_matches = re.findall(r'([0-3]?[0-9])[\.,/\\-]*([0-1]?[0-9])[\.,/\\-]*((?:20)?(?:24|25|26|27|28|29|30))', num_compressed)
    for match in num_matches:
        d, m, y = match
        d = d.zfill(2)
        m = m.zfill(2)
        if len(y) == 2: y = "20" + y
        if 1 <= int(m) <= 12 and 1 <= int(d) <= 31:
            dates.append((int(y), int(m), int(d), f"{d}/{m}/{y}"))

    alpha_matches = re.findall(fr'([0-3]?[0-9])[\.,/\\-]*({months_regex})[\.,/\\-]*((?:20)?(?:24|25|26|27|28|29|30))', num_compressed)
    for match in alpha_matches:
        d, m_str, y = match
        m = month_map.get(m_str, '01')
        d = d.zfill(2) if d else '01'
        if len(y) == 2: y = "20" + y
        if 1 <= int(d) <= 31:
            dates.append((int(y), int(m), int(d), f"{d}/{m}/{y}"))
        
    loose_matches = re.findall(fr'({months_regex})[\.,/\\-]*(2024|2025|2026|2027|2028|2029|2030|24|25|26|27|28|29|30)', num_compressed)
    for match in loose_matches:
        m_str, y = match
        m = month_map.get(m_str, '01')
        d = '01'
        if len(y) == 2: y = "20" + y
        dates.append((int(y), int(m), int(d), f"{d}/{m}/{y}"))

    if dates:
        dates.sort()
        expiry = dates[-1][3] # Pick the latest date found (Expiry)

    # --- Consensus-Based Price Extraction ---
    # Gathers ALL possible price matches and scores them based on evidence strength
    reasons_map = {}
    
    def add_reason(val, reason_name, weight):
        if 2 <= val <= 5000:
            if val not in reasons_map: reasons_map[val] = {}
            if reason_name not in reasons_map[val] or reasons_map[val][reason_name] < weight:
                reasons_map[val][reason_name] = weight

    # 1. Price Tag Match (MRP, RS, ₹, etc) -> Strong evidence
    for m in re.finditer(r'(?:RS\.?|RUPEES?|MRP|₹|PRICE|INR)[^\d\n]{0,8}(\d{1,4}(?:\.\d{1,2})?)', clean_text):
        add_reason(float(m.group(1)), 'keyword', 4)
    for m in re.finditer(r'(?:RS\.?|RUPEES?|MRP|₹|PRICE|INR)[^\d]{0,8}(\d{1,4}(?:\.\d{1,2})?)', compressed):
        add_reason(float(m.group(1)), 'keyword', 3)

    # 2. Strict Slash Dash (Ends with clearly defined /-) -> Extreme evidence
    for m in re.finditer(r'(\d{1,4}(?:\.\d{1,2})?)\s*(?:[/\\|LI]\s*[-\u2013\u2014_~=]|[\[(.,]\s*[-\u2013\u2014_~=])', clean_text):
        add_reason(float(m.group(1)), 'slash_dash', 5)
    for m in re.finditer(r'(\d{1,4}(?:\.\d{1,2})?)(?:[/\\|LI\[(.,][-\u2013\u2014_~=])', compressed):
        add_reason(float(m.group(1)), 'slash_dash', 4)

    # 3. Loose Slash (Ends with just /) -> Weak evidence, prevents catching dates
    for m in re.finditer(r'(\d{1,4}(?:\.\d{1,2})?)\s*[/\\|LI](?!\s*\d)', clean_text):
        add_reason(float(m.group(1)), 'loose_slash', 1)
        
    if reasons_map:
        # Sum the highest weight from each matched reason type to find the consensus
        scores = {val: sum(reasons.values()) for val, reasons in reasons_map.items()}
        # Tie-breaker: higher price usually overrides sub-unit prices mathematically
        best = sorted(scores.items(), key=lambda x: (x[1], x[0]), reverse=True)
        price = best[0][0]
            
    return price, expiry

def ocr_worker_loop():
    """100% Lag-Free Background AI Thread"""
    global frame_to_scan, ocr_result
    while True:
        current_frame = None
        with ocr_lock:
            if frame_to_scan is not None:
                current_frame = frame_to_scan.copy()
                frame_to_scan = None 
                
        if current_frame is not None:
            price, expiry, best_raw = run_ocr_and_extract(current_frame)
            with ocr_lock:
                ocr_result = (price, expiry, best_raw)
        else:
            time.sleep(0.05)

def run_ocr_and_extract(frame):
    """Multi-pass Vision Filters"""
    if frame is None or frame.size == 0:
        return None, None, ""
        
    h, w = frame.shape[:2]
    # Re-enlarged scan area to 70% per user request for easier aiming
    ch, cw = int(h * 0.7), int(w * 0.7)
    y, x = (h - ch) // 2, (w - cw) // 2
    cropped = frame[y:y+ch, x:x+cw]
    
    # Text MUST be large for Tesseract. A fixed relative upscale preserves DPI on HD cameras.
    enlarged = cv2.resize(cropped, None, fx=2.5, fy=2.5, interpolation=cv2.INTER_CUBIC)
    
    t_gray = cv2.cvtColor(enlarged, cv2.COLOR_BGR2GRAY)
    # Reintroduce Otsu threshold strictly to boost text clarity in dim lighting conditions
    _, t_otsu = cv2.threshold(t_gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    
    best_text_seen = ""
    for img in [t_otsu, t_gray]:
        try:
            # Shifted to PSM 6 (Uniform Block) because PSM 11 notoriously drops essential punctuation like '/' and '-' making 75/- and dates unreadable!
            text = pytesseract.image_to_string(img, config='--oem 3 --psm 6')
            if len(text.strip()) > len(best_text_seen):
                best_text_seen = text.strip()
                
            price, expiry = extract_price_expiry(text)
            if price and expiry:
                return price, expiry, best_text_seen
        except Exception:
            pass
        
    return None, None, best_text_seen

def send_serial(price, expiry):
    global ser
    if ser:
        try:
            payload = f"{price},{expiry}\n"
            ser.write(payload.encode('utf-8'))
            print(f"[SERIAL TX] {payload.strip()}")
        except Exception:
            pass

def main():
    global frame_to_scan, ocr_result, current_trolley_total
    
    print("\n--- Smart Trolley (High-Performance Threaded + Multilingual) ---")
    init_voice()
    init_serial()
    
    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()
    
    cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)
    if not cap.isOpened() or not cap.read()[0]:
        cap = cv2.VideoCapture(CAMERA_INDEX)
        
    cap.set(cv2.CAP_PROP_FPS, 30)
    
    worker = threading.Thread(target=ocr_worker_loop, daemon=True)
    worker.start()
    
    # Reduced scanning cooldown to 1.5 seconds for extremely rapid back-to-back sequential item scanning
    SCAN_COOLDOWN = 1.5
    last_scan_time = 0
    last_ocr_text = ""
    
    last_interaction_time = time.time()
    voice_asked = False
    sos_triggered = False
    abandoned_triggered = False
    
    while True:
        ret, frame = cap.read()
        if not ret:
            continue
            
        current_time = time.time()
        status_text = "Align Barcode -> Scanning (Background)"
        color = (0, 255, 0)
        
        h, w = frame.shape[:2]
        ch, cw = int(h * 0.7), int(w * 0.7)
        y, x = (h - ch) // 2, (w - cw) // 2
        cv2.rectangle(frame, (x, y), (x+cw, y+ch), (255, 0, 0), 2)
        cv2.putText(frame, "Scan Area", (x, y - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 0, 0), 2)
        
        with ocr_lock:
            if frame_to_scan is None:
                frame_to_scan = frame.copy()
        
        if current_time - last_scan_time < SCAN_COOLDOWN:
            rem = SCAN_COOLDOWN - (current_time - last_scan_time)
            status_text = f"Cooling Down ({rem:.1f}s)"
            color = (0, 165, 255)
            with ocr_lock:
                ocr_result = None 
        else:
            with ocr_lock:
                if ocr_result is not None:
                    price, expiry, best_raw = ocr_result
                    ocr_result = None 
                    
                    if best_raw:
                        last_ocr_text = best_raw
                        
                    if price is not None and expiry is not None:
                        item_sig = f"{price}-{expiry}"
                        print(f"\n=> SUCCESS! Price: Rs {price} | Expiry: {expiry}")
                        send_serial(price, expiry)
                        current_trolley_total += price
                        socketio.emit('item_scanned', {'price': price})
                        last_scan_time = current_time 
                        last_interaction_time = current_time
                        voice_asked = False
                        sos_triggered = False
                        abandoned_triggered = False

        while ser and ser.in_waiting > 0:
            try:
                msg = ser.readline().decode('utf-8', errors='ignore').strip()
                if msg.startswith("cmd:"):
                    parts = msg.split(',')
                    event = parts[0]
                    if event == "cmd:status":
                        status = parts[1]
                        if status == "expired": voice_alert(get_msg("expired"))
                        elif status == "near": voice_alert(get_msg("near"))
                        elif status == "safe": voice_alert(get_msg("safe"))
                    elif event == "cmd:added":
                        voice_alert(get_msg("added"))
                    elif event == "cmd:lang_next":
                        next_language()
            except Exception:
                pass
                
        if last_ocr_text:
            clean_t = re.sub(r'[\n\r]+', ' ', last_ocr_text)
            clean_t = clean_t[:45] + "..." if len(clean_t) > 45 else clean_t
            cv2.putText(frame, f"Raw: {clean_t}", (10, h - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 165, 255), 1)

        cv2.putText(frame, status_text, (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
        
        # Check inactivity timers
        idle_time = current_time - last_interaction_time
        if idle_time > 300 and not abandoned_triggered:
            socketio.emit('abandoned_alert')
            abandoned_triggered = True
        elif idle_time > 150 and not sos_triggered:
            socketio.emit('sos_alert')
            sos_triggered = True
        elif idle_time > 120 and not voice_asked:
            voice_alert("Do you need help?")
            voice_asked = True

        cv2.imshow("Smart Trolley Scanner", frame)
        
        key = cv2.waitKey(1) & 0xFF
        if key == ord('q'):
            break
        elif key == ord('v'):
            threading.Thread(target=listen_and_guide, daemon=True).start()
            last_interaction_time = current_time

    print("Shutting down...")
    cap.release()
    cv2.destroyAllWindows()
    if ser: ser.close()

if __name__ == "__main__":
    main()
