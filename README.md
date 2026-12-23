# 🛒 Smart Trolley with AI Vision & Multilingual Voice Assistance

[![Repo](https://img.shields.io/badge/GitHub-Smart__Trolley-181717?logo=github)](https://github.com/shwetadraut01-web/Smart_Trolley)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Hardware-ESP8266%20NodeMCU-00979D?logo=arduino&logoColor=white)](https://www.arduino.cc/)
[![Framework](https://img.shields.io/badge/Backend-Flask%20%2B%20SocketIO-000000?logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![Vision](https://img.shields.io/badge/Vision-OpenCV%20%2B%20Tesseract-5C3EE8?logo=opencv&logoColor=white)](https://opencv.org/)

An **IoT and Computer Vision-powered Smart Shopping Trolley** that automates product price and expiry-date verification, maintains a live bill, speaks multilingual alerts, guides shoppers to aisles using voice commands, and streams real-time telemetry to a store manager dashboard.

By combining an **ESP8266 NodeMCU** edge controller (with a DS3231 RTC, 16×2 I2C LCD, status LEDs, and push button) with a **multi-threaded Python vision and speech server** (`OpenCV`, `PyTesseract`, `Flask-SocketIO`, and `SpeechRecognition`), the system reduces manual checkout effort and prevents expired products from being purchased.

---

## 📑 Table of Contents

- [Key Features](#-key-features)
- [System Architecture](#-system-architecture)
- [Hardware Used](#-hardware-used)
- [Pin Wiring Mapping](#-pin-wiring-mapping)
- [Software & Tech Stack](#-software--tech-stack)
- [How It Works](#-how-it-works)
- [Project Structure](#-project-structure)
- [Installation & Setup](#-installation--setup)
- [Usage & Controls](#-usage--controls)
- [Screenshots & Prototype](#-screenshots--prototype)
- [Future Enhancements](#-future-enhancements)

---

## ✨ Key Features

- **Real-Time Price & Expiry OCR** — Multi-pass OpenCV preprocessing (70% central ROI crop, `2.5×` cubic upscaling, Otsu binarization + raw grayscale) fed to Tesseract LSTM (`--oem 3 --psm 6`) in a lag-free background thread.
- **Fault-Tolerant NLP Parsing** — Fixes common OCR substitutions (`O→0`, `l/I→1`, `Z→2`, garbled month strings) and extracts the latest valid date as the expiry date while scoring price candidates via a weighted consensus algorithm.
- **Hardware-Level Expiry Verification** — Compares extracted expiry dates against the DS3231 RTC date on the ESP8266 and categorizes each item:
  - 🔴 **Expired (`≤ 0 days`)**: Red LED, LCD warning, item blocked from bill.
  - 🟡 **Expiring Soon (`1–5 days`)**: Yellow LED, pending confirmation via physical push button.
  - 🟢 **Safe (`> 5 days`)**: Green LED, auto-added to the live cart bill.
- **Multilingual Voice Alerts** — Speaks status prompts in **5 languages** (**English, Hindi, Marathi, Gujarati, Bengali**), cycled with a long press on the trolley button, using non-blocking native Windows Speech Synthesis (`System.Speech`).
- **Voice-Guided Aisle Navigation** — Press `v` and ask where an item is (e.g., *"Where is the milk?"*) or say *"checkout"* to highlight the target aisle or counter on the live store map.
- **Dual Web Interfaces (Flask-SocketIO)**:
  - **Customer Tablet View (`/`)**: Live total bill, scanned items, interactive store map, and manual **Call for Assistance** button.
  - **Manager Command Center (`/admin`)**: Password-protected dashboard with live revenue chart, active scans, store status, topology map, and real-time SOS/abandonment alerts.
- **Inactivity & Safety Watchdog** — Triggers a spoken help prompt after **120 s**, an SOS alert to `/admin` after **150 s**, and an abandoned-cart alert after **300 s** of inactivity.
- **Offline Demo Mode** — Automatically continues running the vision server and web dashboards even if the ESP8266 serial port is disconnected.

---

## 🏗️ System Architecture

### Architecture Overview

![Smart Trolley System Architecture](images/architecture.png)

### End-to-End Data Flow

```mermaid
flowchart TD
    subgraph Input["User & Physical Inputs"]
        CAM["Webcam / Camera Feed"]
        MIC["Microphone (Voice Queries)"]
        BTN["Push Button (Confirm / Language)"]
    end

    subgraph Vision["Python Vision & Orchestration Server (main.py)"]
        PRE["ROI Crop (70%) + 2.5x Cubic Upscale"]
        OCR["Multi-Pass Tesseract OCR (Otsu + Grayscale, PSM 6)"]
        NLP["NLP Error Correction & Consensus Parser"]
        STT["SpeechRecognition + AISLE_MAP Router"]
        WD["Inactivity Watchdog (120s / 150s / 300s)"]
        FLASK["Flask + Flask-SocketIO Server (Port 5000)"]
        TTS["Windows PowerShell SAPI5 TTS (5 Languages)"]
    end

    subgraph Edge["ESP8266 NodeMCU Edge Controller"]
        MCU["ESP8266 Firmware (.ino)"]
        RTC["DS3231 RTC Module"]
        EXP{"Expiry Check (diffDays)"}
        RED["Red LED: Expired (Blocked)"]
        YEL["Yellow LED: Near Expiry (Pending Press)"]
        GRN["Green LED: Safe (Auto-Add)"]
        LCD["16x2 I2C LCD Display"]
    end

    subgraph Clients["Web Interfaces & Feedback"]
        CUST["Customer Tablet UI (/)"]
        ADMIN["Manager Command Center (/admin)"]
    end

    CAM --> PRE --> OCR --> NLP
    NLP -- "Serial TX @ 115200 (price,dd/mm/yyyy)" --> MCU
    RTC --> EXP
    MCU --> EXP
    EXP -- "<= 0 days" --> RED
    EXP -- "1-5 days" --> YEL
    EXP -- "> 5 days" --> GRN
    BTN --> MCU
    MCU --> LCD
    MCU -- "Serial RX (cmd:status / cmd:added / cmd:lang_next)" --> TTS
    NLP --> FLASK
    MIC --> STT --> FLASK
    STT --> TTS
    WD --> FLASK
    WD --> TTS
    FLASK <--> CUST
    FLASK <--> ADMIN
```

### Serial Communication Protocol (`COM6` @ `115200` baud)

| Direction | Packet Format | Purpose |
| :--- | :--- | :--- |
| Python → ESP8266 | `<price>,<dd/mm/yyyy>\n` | Sends extracted item price and expiry date for validation. |
| ESP8266 → Python | `cmd:status,expired,<price>` | Signals an expired item (triggers Red LED & warning voice alert). |
| ESP8266 → Python | `cmd:status,near,<price>` | Signals a near-expiry item awaiting button confirmation. |
| ESP8266 → Python | `cmd:added,<price>,<total>` | Confirms an item was added (auto-add or button press) with updated bill. |
| ESP8266 → Python | `cmd:lang_next` | Long-press event to cycle voice language mode. |

---

## 🔧 Hardware Used

| Component | Model / Spec | Role in System |
| :--- | :--- | :--- |
| **Microcontroller** | NodeMCU ESP8266 (ESP-12E) | Edge controller for expiry math, button debouncing, LED/LCD control, and serial sync. |
| **Real-Time Clock** | DS3231 I2C RTC Module | Provides reference date/time for expiry comparison against scanned labels. |
| **Display** | 16×2 Character LCD with I2C Backpack (`0x27`) | Shows status (`Ready to scan`, `Expired! Do Not Buy`, `Soon Exp(!)`), item price, and live total. |
| **Status LEDs** | 3× LEDs (Red, Yellow, Green) + current-limiting resistors | Visual feedback for **Expired** (Red), **Near Expiry** (Yellow), and **Safe** (Green) items. |
| **Push Button** | Momentary tactile microswitch | **Short press**: confirms near-expiry item addition; **Long press (>1.5 s)**: switches language. |
| **Camera** | USB Webcam / Integrated PC Camera (`CAMERA_INDEX = 0`) | Captures product packaging frames for OCR price and expiry extraction. |
| **Microphone & Speaker** | PC / USB Microphone & Audio Output | Captures shopper voice queries and plays multilingual spoken alerts. |
| **Host Computer** | Windows PC (Python 3.10+) | Runs OpenCV/Tesseract OCR, SpeechRecognition, Flask-SocketIO server, and PowerShell SAPI5 TTS. |
| **Prototyping Supplies** | Breadboard, jumper wires, USB data cable | Circuit assembly and serial UART link (`115200` baud) between PC and NodeMCU. |

### Pin Wiring Mapping

| NodeMCU ESP8266 Pin | GPIO | Connected Component | Function / Notes |
| :--- | :--- | :--- | :--- |
| **D1** | GPIO 5 | 16×2 I2C LCD & DS3231 RTC | I2C Clock (`SCL`) |
| **D2** | GPIO 4 | 16×2 I2C LCD & DS3231 RTC | I2C Data (`SDA`) |
| **D3** | GPIO 0 | Push Button | Digital Input (`INPUT_PULLUP`; connect other side to `GND`) |
| **D5** | GPIO 14 | Green LED (Anode) | Digital Output — **Safe** item (auto-added) |
| **D6** | GPIO 12 | Yellow LED (Anode) | Digital Output — **Expiring soon** (pending press) |
| **D7** | GPIO 13 | Red LED (Anode) | Digital Output — **Expired** (blocked) |
| **3V3 / GND** | — | All Modules | Power and common ground rail (check LCD/RTC voltage rating) |

---

## 💻 Software & Tech Stack

- **Embedded Firmware**: Arduino C++ (`Wire.h`, `LiquidCrystal_I2C.h`, `RTClib.h`)
- **Vision & OCR**: Python 3.10+, OpenCV (`opencv-python`), Tesseract OCR (`pytesseract`), NumPy (`numpy`)
- **Backend & Real-Time Sync**: Flask, Flask-SocketIO (`threading` async mode), PySerial (`pyserial`)
- **Speech & Multilingual TTS**: `SpeechRecognition` (Google Web Speech API), `pyaudio`, native Windows PowerShell `System.Speech.Synthesis.SpeechSynthesizer`
  *(chosen over `pyttsx3` to prevent Windows COM apartment threading freezes alongside OpenCV and SocketIO)*
- **Frontend UI**: HTML5, Vanilla CSS, ES6 JavaScript, Socket.IO client, Chart.js, Phosphor Icons

---

## 🔬 How It Works

### 1. Multi-Pass Vision & OCR Pipeline

```text
Camera Frame (30 FPS)
   │
   ▼
Center ROI Crop (70% × 70% box) ──► Filters out shelf/background clutter
   │
   ▼
2.5× Cubic Upscale (INTER_CUBIC) ─► Improves small label character DPI
   │
   ├──► Pass 1: Grayscale + Otsu Binarization ──► Tesseract (--oem 3 --psm 6)
   └──► Pass 2: Raw Grayscale ──────────────────► Tesseract (--oem 3 --psm 6)
   │
   ▼
NLP Error Correction & Consensus Parser
```

- `--psm 6` (uniform block of text) is used instead of sparse text (`--psm 11`) so critical delimiters such as `/` and `-` in dates and Indian retail price tags (e.g., `75/-`) are preserved.

### 2. Expiry Date Extraction

1. Uppercases text, removes whitespace, and fixes common OCR digit misreads (`O→0`, `l/I→1`, `Z→2`) plus garbled month tokens (`3AN→JAN`, `3UN→JUN`, `3UL→JUL`, `0CT→OCT`, `N0V→NOV`, `J4N→JAN`).
2. Matches three date formats:
   - **Numeric**: `DD/MM/YYYY`, `DD.MM.YY`, `DD-MM-YY` (even with dropped separators)
   - **Alphanumeric month**: `15-AUG-2026`, `12.DEC.25`
   - **Month-year**: `JUN/2027` (defaults day to `01`)
3. Sorts all detected dates and selects the **latest date** as the expiry date to avoid picking manufacturing/packing dates.

### 3. Consensus-Based Price Scoring

Candidate numbers in the range `₹2–₹5000` are scored by contextual evidence:

| Pattern | Example | Weight |
| :--- | :--- | :---: |
| Strict slash-dash (raw text) | `75/-`, `199/--`, `450/=` | **5** |
| Price keyword (raw text) | `MRP Rs 150`, `₹49.99`, `INR 25` | **4** |
| Strict slash-dash (compressed text) | `299/-` | **4** |
| Price keyword (compressed text) | `MRP150`, `RS.25` | **3** |
| Loose trailing slash (raw text) | `99/` | **1** |

Weights are summed per candidate value; the highest score wins (tie-breaker: higher numerical value).

### 4. Voice Navigation & Store Aisle Map

```text
┌────────────────────────────────────┐
│  [Aisle 1]    Pathway    [Aisle 4] │
│  Milk / Dairy    │       Fruits &  │
│                  │       Veggies   │
│  [Aisle 2]       │       [Aisle 5] │
│  Bread           │       Snacks &  │
│                  │       Biscuits  │
│  [Aisle 3]       │      [Counter 2]│
│  Medicines       │       Checkout  │
└────────────────────────────────────┘
```

Saying a mapped keyword highlights the matching aisle on the customer UI via `highlight_map` and reads the direction aloud. Saying `"checkout"`, `"done shopping"`, `"take me to cashier"`, `"finished"`, or `"done"` triggers `checkout_ready` and announces the final total with directions to **Counter 2**.

---

## 📁 Project Structure

```text
Smart_Trolley/
├── README.md
├── smart_trolley_firmware/
│   └── smart_trolley_firmware.ino   # NodeMCU ESP8266 firmware (RTC, LCD, LEDs, button)
├── vision_system/
│   ├── main.py                      # OpenCV + OCR + Serial + Voice + Flask-SocketIO server
│   ├── requirements.txt             # Python dependencies
│   ├── test_regex.py                # Standalone test script for price/expiry regex parsing
│   └── templates/
│       ├── customer.html            # Customer tablet dashboard (/)
│       ├── dashboard.html           # Manager command center (/admin)
│       └── login.html               # Manager login portal (/login)
└── images/
    ├── architecture.png             # System architecture diagram
    ├── Hardware.png.jpeg            # Breadboard hardware prototype
    ├── vision.png                   # OpenCV scanner window & terminal log
    ├── Dashboard.png                # Customer tablet UI screenshot
    ├── admin.png                    # Manager command center screenshot
    └── Terminal.png                 # Serial TX & multilingual voice log
```

---

## ⚙️ Installation & Setup

### Prerequisites

1. **Python 3.10+**
2. **Tesseract OCR Engine** (Windows: install from [UB Mannheim Tesseract builds](https://github.com/UB-Mannheim/tesseract/wiki) and add `C:\Program Files\Tesseract-OCR` to your `PATH`).
3. **Arduino IDE** with ESP8266 board support installed (`NodeMCU 1.0 (ESP-12E Module)`).
4. **Arduino Libraries** (via *Tools → Manage Libraries*):
   - `LiquidCrystal I2C`
   - `RTClib` (by Adafruit)

### 1. Clone & Configure the Vision Server

```bash
git clone https://github.com/shwetadraut01-web/Smart_Trolley.git
cd Smart_Trolley/vision_system
pip install -r requirements.txt
```

Check the configuration constants at the top of `vision_system/main.py` if your setup differs:

```python
CAMERA_INDEX = 0       # Change if using an external USB webcam
SERIAL_PORT = 'COM6'   # Match your NodeMCU COM port in Device Manager
BAUD_RATE = 115200
```

> **Note on `pyttsx3`**: `requirements.txt` retains `pyttsx3` for legacy compatibility, while `main.py` uses Windows PowerShell `System.Speech` for thread-safe audio output. On non-Windows OSes, `voice_alert()` safely skips PowerShell playback and still logs messages to the terminal.

### 2. Flash the ESP8266 Firmware

1. Open `smart_trolley_firmware/smart_trolley_firmware.ino` in the Arduino IDE.
2. Select board **`NodeMCU 1.0 (ESP-12E Module)`** and your connected COM port.
3. Click **Upload**.

> **RTC Demo Date Note**: In the current firmware, `rtc.adjust(DateTime(2026, 3, 11, 12, 0, 0))` and `currentDate(2026, 3, 11, 12, 0, 0)` are fixed to guarantee consistent demo math if the RTC battery/module is unavailable. To use live RTC time in deployment, set the RTC once and replace `currentDate` with `rtc.now()`.

### 3. Run the System

```bash
cd vision_system
python main.py
```

Open in your browser:
- **Customer Tablet UI**: `http://localhost:5000/`
- **Manager Command Center**: `http://localhost:5000/admin` (default password: `admin123`)

---

## 🎮 Usage & Controls

| Control | Action |
| :--- | :--- |
| **Align packaging inside blue box** | Automatically scans price & expiry every `1.5 s` after a valid read. |
| **Press `v`** (in OpenCV window) | Starts voice assistant listening for aisle queries or checkout phrases. |
| **Press `q`** (in OpenCV window) | Cleanly releases camera, closes windows, and disconnects serial port. |
| **Hardware button — Short press** | Confirms and adds a **yellow / near-expiry** item to the bill. |
| **Hardware button — Long press (>1.5 s)** | Cycles voice language (`English → Hindi → Marathi → Gujarati → Bengali`). |
| **Call For Assistance (Web UI)** | Emits a manual `sos_alert` to the Manager Command Center. |

---

## 📸 Screenshots & Prototype

### Hardware Prototype
Breadboard assembly with NodeMCU ESP8266, Red/Yellow/Green status LEDs, and 16×2 I2C LCD actively displaying an **Expired** product alert:

![Physical Hardware Prototype](images/Hardware.png.jpeg)

### Computer Vision Scanner
Live OpenCV ROI capture window detecting label text alongside terminal serial TX and voice alerts:

![Computer Vision Scanner](images/vision.png)

### Customer Tablet UI (`/`)
Live cart total, basket feed, interactive aisle map, and manual assistance button:

![Customer Tablet Interface](images/Dashboard.png)

### Manager Command Center (`/admin`)
Real-time revenue analytics, active trolley status, SOS alarm banner, smart shelf inventory panel, and store topology matrix:

![Manager Command Center Dashboard](images/admin.png)

### Terminal & Multilingual Voice Log
Example serial transmission and live language switching from English to Hindi:

![Terminal Output Log](images/Terminal.png)

---

## 🚀 Future Enhancements

- **Deep Object Detection**: Add YOLOv8-tiny or MobileNet-SSD to identify items visually alongside OCR.
- **Load Cell Weight Auditing**: Integrate an HX711 amplifier and strain-gauge load cells under the basket to detect unscanned items.
- **Hardware Barcode Scanner**: Pair a UART laser barcode module (e.g., GM65) for instant SKU lookup while keeping the camera for expiry-date checks.
- **Cloud Database & Dynamic Checkout QR**: Sync product catalogs and bills with PostgreSQL/Firebase and generate a signed checkout QR code for POS terminals.
- **Cross-Platform TTS & Stronger Auth**: Replace the hardcoded demo admin password and Windows-specific TTS call with environment variables and cross-platform audio synthesis.

---

## 📂 Repository

Source code: [https://github.com/shwetadraut01-web/Smart_Trolley](https://github.com/shwetadraut01-web/Smart_Trolley)
