<div align="center">

# Smart Trolley

**AI Vision, IoT Expiry Verification & Multilingual Voice Assistance for Automated Retail**

[![Repository](https://img.shields.io/badge/GitHub-Smart__Trolley-181717?style=for-the-badge&logo=github)](https://github.com/shwetadraut01-web/Smart_Trolley)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![ESP8266](https://img.shields.io/badge/MCU-ESP8266%20NodeMCU-00979D?style=for-the-badge&logo=arduino&logoColor=white)](https://www.arduino.cc/)
[![OpenCV](https://img.shields.io/badge/Vision-OpenCV%20%2B%20Tesseract-5C3EE8?style=for-the-badge&logo=opencv&logoColor=white)](https://opencv.org/)
[![Flask](https://img.shields.io/badge/Backend-Flask--SocketIO-000000?style=for-the-badge&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)

*An end-to-end edge IoT and computer vision prototype that scans product prices and expiry dates in real time, validates freshness on-device, guides shoppers by voice, and streams live cart telemetry to a store management dashboard.*

[Overview](#overview) · [Architecture](#system-architecture) · [Hardware](#hardware-used) · [Pipeline](#core-pipeline) · [Setup](#getting-started) · [API & Events](#web-routes--socketio-events) · [Roadmap](#roadmap)

</div>

---

## Overview

Traditional retail checkout creates long queues, manual billing errors, and no point-of-selection safety check for expired goods. **Smart Trolley** addresses these problems by splitting work between a multi-threaded **Python vision and speech server** and an **ESP8266 NodeMCU edge controller**:

- **Automated Billing & OCR**: Reads product price tags and expiry dates directly from a live camera feed without requiring barcode database lookups.
- **On-Device Expiry Validation**: Compares scanned expiry dates against a **DS3231 Real-Time Clock (RTC)** module and enforces immediate add/warn/block rules via LEDs and a 16×2 I2C LCD.
- **Inclusive Multilingual UX**: Speaks alerts in **5 Indian languages** (English, Hindi, Marathi, Gujarati, and Bengali) and provides hands-free voice aisle navigation.
- **Real-Time Store Monitoring**: Synchronizes live cart totals, aisle highlights, checkout cues, and shopper safety alerts (`SOS` / abandoned cart) across customer and manager web interfaces over WebSockets.

### Key Highlights

| Capability | Implementation |
| :--- | :--- |
| **Non-Blocking Vision** | Background OCR thread (`ocr_worker_loop`) keeps the live video feed responsive with a `1.5 s` scan cooldown. |
| **Multi-Pass OCR** | `70%` center ROI crop → `2.5×` cubic upscale → Otsu binarization + raw grayscale → Tesseract LSTM (`--oem 3 --psm 6`). |
| **Fault-Tolerant Parsing** | Corrects common OCR misreads (`O→0`, `l/I→1`, `Z→2`, garbled month names) and scores price candidates via weighted consensus. |
| **Expiry Enforcement** | `≤ 0 days`: Blocked (Red LED) · `1–5 days`: Pending confirmation (Yellow LED) · `> 5 days`: Auto-added (Green LED). |
| **Multilingual Voice** | 5 languages cycled via a long press (`> 1.5 s`) on the hardware button using non-blocking Windows SAPI5 speech synthesis. |
| **Safety Watchdog** | Spoken help prompt after `120 s`, manager `SOS` alert after `150 s`, and abandoned-cart alert after `300 s` of inactivity. |
| **Offline Resilience** | Gracefully falls back to **Offline Demo Mode** when the ESP8266 serial port is unavailable. |

---

## System Architecture

```mermaid
flowchart TB
    subgraph Inputs["Physical & User Inputs"]
        CAM["USB / Integrated Camera<br/>(30 FPS)"]
        MIC["Microphone<br/>(Voice Queries)"]
        BTN["Tactile Push Button<br/>(Confirm / Language Switch)"]
    end

    subgraph Server["Python Vision & Orchestration Server (vision_system/main.py)"]
        PRE["ROI Crop (70%) +<br/>2.5x Cubic Upscaling"]
        OCR["Multi-Pass Tesseract OCR<br/>(Otsu + Grayscale, PSM 6)"]
        NLP["NLP Error Correction &<br/>Consensus Price/Date Parser"]
        STT["SpeechRecognition +<br/>AISLE_MAP Router"]
        WD["Inactivity Watchdog<br/>(120s / 150s / 300s)"]
        FLASK["Flask + Flask-SocketIO<br/>(0.0.0.0:5000)"]
        TTS["PowerShell SAPI5 TTS<br/>(EN / HI / MR / GU / BN)"]
    end

    subgraph Edge["Edge Hardware Controller (smart_trolley_firmware.ino)"]
        MCU["NodeMCU ESP8266<br/>(ESP-12E)"]
        RTC["DS3231 RTC Module<br/>(I2C)"]
        CHK{"Expiry Audit<br/>(diffDays)"}
        RED["Red LED — Blocked<br/>(diffDays <= 0)"]
        YEL["Yellow LED — Pending<br/>(1 <= diffDays <= 5)"]
        GRN["Green LED — Auto-Add<br/>(diffDays > 5)"]
        LCD["16x2 I2C LCD<br/>(Address 0x27)"]
    end

    subgraph UI["Web Dashboards"]
        CUST["Customer Tablet View<br/>(/)"]
        ADMIN["Manager Command Center<br/>(/admin)"]
    end

    CAM --> PRE --> OCR --> NLP
    NLP -- "UART TX · 115200 baud<br/>price,dd/mm/yyyy" --> MCU
    RTC --> CHK
    MCU --> CHK
    CHK -- "<= 0" --> RED
    CHK -- "1–5" --> YEL
    CHK -- "> 5" --> GRN
    BTN --> MCU
    MCU --> LCD
    MCU -- "UART RX · cmd:status /<br/>cmd:added / cmd:lang_next" --> TTS

    NLP --> FLASK
    MIC --> STT --> FLASK
    STT --> TTS
    WD --> FLASK
    WD --> TTS
    FLASK <--> CUST
    FLASK <--> ADMIN
```

### Serial Communication Protocol

Link settings: **`COM6`** (configurable in `main.py`) at **`115200` baud**, newline-terminated UTF-8 packets.

| Direction | Packet Format | Description |
| :--- | :--- | :--- |
| Server → ESP8266 | `<price>,<dd/mm/yyyy>\n` | Transmits parsed price and expiry date for hardware validation. |
| ESP8266 → Server | `cmd:status,expired,<price>` | Item is expired; Red LED turns on and purchase is blocked. |
| ESP8266 → Server | `cmd:status,near,<price>` | Item expires within 5 days; Yellow LED turns on pending button press. |
| ESP8266 → Server | `cmd:added,<price>,<total>` | Item added (auto-add or button confirmation) with updated cart total. |
| ESP8266 → Server | `cmd:lang_next` | Long press detected; cycles active spoken language mode. |

---

## Hardware Used

### Bill of Materials

| Component | Specification | Function |
| :--- | :--- | :--- |
| **Microcontroller** | NodeMCU ESP8266 (ESP-12E) | Runs expiry validation logic, debounces button input, drives LEDs/LCD, and handles serial telemetry. |
| **Real-Time Clock** | DS3231 I2C RTC Module | Supplies reference calendar date for expiry-day calculation. |
| **Display** | 16×2 Character LCD with I2C Backpack (`0x27`) | Displays scan readiness, expiry status warnings, item price, and live running total. |
| **Status Indicators** | Red, Yellow, and Green LEDs + resistors | Instant visual coding for expired, near-expiry, and safe products. |
| **Push Button** | Momentary tactile microswitch | Short press confirms near-expiry items; long press (`> 1.5 s`) switches language. |
| **Camera** | USB Webcam / Integrated PC Camera (`CAMERA_INDEX = 0`) | Streams live frames of product packaging to the OCR pipeline. |
| **Audio I/O** | PC / USB Microphone & Speaker | Captures voice queries and plays multilingual spoken alerts. |
| **Host System** | Windows PC (Python 3.10+) | Executes computer vision, OCR, speech recognition, Flask-SocketIO server, and SAPI5 TTS. |
| **Interconnect** | Breadboard, jumper wires, USB data cable | Prototyping assembly and UART communication with the host PC. |

### ESP8266 Pin Wiring Mapping

| NodeMCU Pin | GPIO | Peripheral | Function / Wiring Note |
| :--- | :--- | :--- | :--- |
| **D1** | GPIO 5 | 16×2 I2C LCD & DS3231 RTC | I2C Clock (`SCL`) |
| **D2** | GPIO 4 | 16×2 I2C LCD & DS3231 RTC | I2C Data (`SDA`) |
| **D3** | GPIO 0 | Tactile Push Button | `INPUT_PULLUP` (wire opposite leg to `GND`) |
| **D5** | GPIO 14 | Green LED (Anode) | Output — **Safe** item (auto-added to bill) |
| **D6** | GPIO 12 | Yellow LED (Anode) | Output — **Near-expiry** item (awaiting confirmation) |
| **D7** | GPIO 13 | Red LED (Anode) | Output — **Expired** item (blocked) |
| **3V3 / GND** | — | All Modules | Regulated power rail and common ground *(verify LCD/RTC voltage)* |

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Embedded Firmware** | Arduino C++, `Wire.h`, `LiquidCrystal_I2C.h`, `RTClib.h` |
| **Computer Vision & OCR** | Python 3.10+, OpenCV (`opencv-python`), Tesseract OCR (`pytesseract`), NumPy |
| **Backend & Messaging** | Flask, Flask-SocketIO (`threading` mode), PySerial |
| **Voice & Speech** | `SpeechRecognition` (Google Web Speech API), `pyaudio`, Windows PowerShell `System.Speech` |
| **Frontend Interfaces** | HTML5, Vanilla CSS, ES6 JavaScript, Socket.IO Client, Chart.js, Phosphor Icons |

> **Why native PowerShell `System.Speech`?** On Windows, `pyttsx3` frequently deadlocks in multi-threaded apps running alongside OpenCV and SocketIO due to COM apartment conflicts. Spawning an asynchronous, windowless PowerShell synthesizer ensures reliable, non-blocking audio playback.

---

## Core Pipeline

### 1. Multi-Pass Image Preprocessing & OCR

```text
Raw Camera Frame (30 FPS)
   │
   ▼
Center ROI Crop (70% × 70%) ───────► Removes background shelf clutter
   │
   ▼
2.5× Cubic Upscale (INTER_CUBIC) ──► Enhances small-font DPI for OCR
   │
   ├──► Pass 1: Grayscale + Otsu Threshold ──► Tesseract (--oem 3 --psm 6)
   └──► Pass 2: Raw Grayscale ───────────────► Tesseract (--oem 3 --psm 6)
   │
   ▼
NLP Error Correction & Consensus Parser
```

Tesseract page segmentation mode `--psm 6` (uniform block of text) is intentionally selected over `--psm 11` so critical punctuation such as `/` and `-` in dates and price formats (`75/-`) is preserved.

### 2. Expiry Date Parsing

1. Normalizes text to uppercase, strips whitespace, and fixes common OCR substitutions (`O→0`, `l/I→1`, `Z→2`, and month artifacts such as `3AN→JAN`, `3UN→JUN`, `3UL→JUL`, `0CT→OCT`, `N0V→NOV`, `J4N→JAN`).
2. Matches **three date patterns**: numeric (`DD/MM/YYYY`, `DD.MM.YY`, `DD-MM-YY`), alphanumeric month (`15-AUG-2026`, `12.DEC.25`), and month-year (`JUN/2027`, defaulting day to `01`).
3. Sorts all valid matches and chooses the **latest date** as the expiry date to avoid confusing manufacturing dates with expiration dates.

### 3. Weighted Consensus Price Extraction

Retail labels contain many competing numbers (weights, batch codes, phone numbers, dates). Candidates in `₹2–₹5000` are scored by contextual evidence:

| Pattern | Examples | Weight |
| :--- | :--- | :---: |
| Strict slash-dash (raw text) | `75/-`, `199/--`, `450/=` | **5** |
| Price keyword (raw text) | `MRP Rs 150`, `₹49.99`, `INR 25` | **4** |
| Strict slash-dash (compressed text) | `299/-` | **4** |
| Price keyword (compressed text) | `MRP150`, `RS.25` | **3** |
| Loose trailing slash (raw text) | `99/` | **1** |

Scores are summed per unique value across evidence categories; the highest total wins (ties favor the higher value).

### 4. Voice Navigation & Store Topology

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

Asking for a mapped item highlights the corresponding aisle on the web UI and announces the location aloud. Phrases such as *"checkout"*, *"done shopping"*, *"take me to cashier"*, *"finished"*, or *"done"* announce the total bill and direct the shopper to **Counter 2**.

---

## Repository Structure

```text
Smart_Trolley/
├── README.md
├── smart_trolley_firmware/
│   └── smart_trolley_firmware.ino   # ESP8266 NodeMCU firmware (RTC, LCD, LEDs, button)
└── vision_system/
    ├── main.py                      # OpenCV, OCR, serial bridge, voice & Flask-SocketIO server
    ├── requirements.txt             # Python dependencies
    ├── test_regex.py                # Standalone test script for price/expiry regex logic
    └── templates/
        ├── customer.html            # Customer tablet UI (/)
        ├── dashboard.html           # Manager command center (/admin)
        └── login.html               # Manager authentication portal (/login)
```

---

## Getting Started

### Prerequisites

- **Python 3.10+**
- **Tesseract OCR Engine** — On Windows, install from [UB Mannheim Tesseract](https://github.com/UB-Mannheim/tesseract/wiki) and add `C:\Program Files\Tesseract-OCR` to your system `PATH`.
- **Arduino IDE** with the **ESP8266** board package installed (`NodeMCU 1.0 (ESP-12E Module)`).
- **Arduino Libraries** (*Tools → Manage Libraries*): `LiquidCrystal I2C` and `RTClib` (Adafruit).

### 1. Install the Vision Server

```bash
git clone https://github.com/shwetadraut01-web/Smart_Trolley.git
cd Smart_Trolley/vision_system
pip install -r requirements.txt
```

Adjust hardware constants in `vision_system/main.py` if needed:

```python
CAMERA_INDEX = 0       # Index for USB or integrated camera
SERIAL_PORT = 'COM6'   # Match your NodeMCU port in Device Manager
BAUD_RATE = 115200
```

> **Note:** `requirements.txt` retains `pyttsx3` for legacy compatibility; `main.py` uses Windows PowerShell `System.Speech` for audio output (non-Windows hosts safely skip playback and log alerts to the console).

### 2. Flash the ESP8266 Firmware

1. Open `smart_trolley_firmware/smart_trolley_firmware.ino` in Arduino IDE.
2. Select **`NodeMCU 1.0 (ESP-12E Module)`** and your assigned COM port.
3. Upload the sketch.

> **Demo RTC Note:** The firmware currently sets a fixed reference date (`2026-03-11 12:00:00`) for reproducible demo testing even if the RTC backup battery is uncalibrated. For production use, sync the DS3231 once and replace `currentDate` with `rtc.now()`.

### 3. Run the Application

```bash
cd vision_system
python main.py
```

Open either interface in your browser:
- **Customer Tablet UI**: `http://localhost:5000/`
- **Manager Command Center**: `http://localhost:5000/admin` *(default demo password: `admin123`)*

---

## Usage & Controls

| Interaction | Behavior |
| :--- | :--- |
| **Present label inside blue ROI box** | Continuously scans in the background; `1.5 s` cooldown after each valid read. |
| **Press `v`** *(OpenCV window)* | Activates voice assistant to query aisle locations or initiate checkout. |
| **Press `q`** *(OpenCV window)* | Releases camera, closes OpenCV windows, and closes the serial connection. |
| **Short press** *(Hardware button)* | Confirms and adds a pending **near-expiry (yellow)** item to the bill. |
| **Long press `> 1.5 s`** *(Hardware button)* | Cycles spoken language: `English → Hindi → Marathi → Gujarati → Bengali`. |
| **Call For Assistance** *(Customer UI)* | Sends an immediate `sos_alert` to the Manager Command Center. |

---

## Web Routes & Socket.IO Events

### HTTP Routes

| Route | Method | Description |
| :--- | :--- | :--- |
| `/` | `GET` | Renders the Customer Tablet dashboard (`customer.html`). |
| `/login` | `GET, POST` | Manager authentication form (`login.html`). |
| `/admin` | `GET` | Session-protected Manager Command Center (`dashboard.html`). |
| `/logout` | `GET` | Clears the manager session and redirects to `/login`. |

### Socket.IO Events

| Event | Direction | Payload | Purpose |
| :--- | :--- | :--- | :--- |
| `init_state` | Server → Client | `{ total }` | Sends current cart total when a client connects. |
| `item_scanned` | Server → Client | `{ price }` | Broadcasts a validated item scan to live dashboards. |
| `highlight_map` | Server → Client | `{ aisle, item }` | Highlights the requested aisle after a voice query. |
| `checkout_ready` | Server → Client | `{ total }` | Signals shopper readiness to proceed to Counter 2. |
| `manual_sos` | Client → Server | — | Triggered by the customer assistance button. |
| `sos_alert` | Server → Client | — | Raised on manual assistance request or after `150 s` idle. |
| `abandoned_alert` | Server → Client | — | Raised after `300 s` of cart inactivity. |

---

## Roadmap

- [ ] **Object Detection**: Integrate YOLOv8-tiny or MobileNet-SSD to identify SKUs visually alongside OCR.
- [ ] **Weight Auditing**: Add an HX711 amplifier and load cells under the basket to detect unscanned items.
- [ ] **Dedicated Barcode Module**: Pair a UART laser scanner (e.g., GM65) for instant SKU lookup while keeping the camera for expiry verification.
- [ ] **Cloud Catalog & QR Checkout**: Sync inventory/bills with PostgreSQL or Firebase and emit a signed checkout QR code for POS terminals.
- [ ] **Production Hardening**: Move admin credentials to environment variables, add cross-platform TTS, and use live `rtc.now()` timestamps.

---

<div align="center">

**Repository:** [github.com/shwetadraut01-web/Smart_Trolley](https://github.com/shwetadraut01-web/Smart_Trolley)

</div>
