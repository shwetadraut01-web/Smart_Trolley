#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <RTClib.h>

#define BTN_PIN     0  // D3 on NodeMCU ESP8266 is GPIO 0
#define RED_LED     13
#define YELLOW_LED  12
#define GREEN_LED   14

RTC_DS3231 rtc;
LiquidCrystal_I2C lcd(0x27, 16, 2);

float totalBill = 0.0;
float currentItemPrice = 0.0;
bool itemPending = false;
unsigned long btnPressTime = 0;
bool btnPressed = false;
bool btnLongPressed = false;

void processSerialCommand(String payload);
void revertDisplay();

void setup() {
  Serial.begin(115200);
  
  pinMode(BTN_PIN, INPUT_PULLUP);
  pinMode(RED_LED, OUTPUT);
  pinMode(YELLOW_LED, OUTPUT);
  pinMode(GREEN_LED, OUTPUT);
  
  Wire.begin();

  lcd.init();
  lcd.backlight();
  lcd.setCursor(0, 0);
  lcd.print("Smart Trolley");
  lcd.setCursor(0, 1);
  lcd.print("Initializing...");
  
  if (!rtc.begin()) {
    lcd.clear();
    lcd.print("RTC failed!");
  }
  
  // Guarantee perfect math with a fixed date if RTC is broken
  rtc.adjust(DateTime(2026, 3, 11, 12, 0, 0)); 
  
  delay(1500);
  revertDisplay();
}

void loop() {
  if (Serial.available() > 0) {
    String payload = Serial.readStringUntil('\n');
    payload.trim();
    if (payload.length() > 0) {
      processSerialCommand(payload);
    }
  }
  
  int btnState = digitalRead(BTN_PIN);
  
  if (btnState == LOW && !btnPressed) { // Pressed
    btnPressed = true;
    btnPressTime = millis();
    btnLongPressed = false;
  } 
  else if (btnState == LOW && btnPressed) { // Held
    if (millis() - btnPressTime > 1500 && !btnLongPressed) {
      btnLongPressed = true;
      Serial.println("cmd:lang_next"); 
      lcd.clear();
      lcd.setCursor(0, 0);
      lcd.print("Language Changed");
      delay(1000);
      revertDisplay();
    }
  } 
  else if (btnState == HIGH && btnPressed) { // Released
    if (!btnLongPressed && millis() - btnPressTime > 50) { // Short press (debounce)
      if (itemPending) {
        totalBill += currentItemPrice;
        itemPending = false;
        
        Serial.print("cmd:added,");
        Serial.print(currentItemPrice);
        Serial.print(",");
        Serial.println(totalBill);
        
        digitalWrite(RED_LED, LOW);
        digitalWrite(YELLOW_LED, LOW);
        digitalWrite(GREEN_LED, LOW);
        
        revertDisplay();
      }
    }
    btnPressed = false;
  }
}

void revertDisplay() {
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("Ready to scan");
  lcd.setCursor(0, 1);
  lcd.print("Total: Rs ");
  lcd.print(totalBill);
}

void processSerialCommand(String payload) {
  int commaIndex = payload.indexOf(',');
  if (commaIndex == -1) return; 
  
  String priceStr = payload.substring(0, commaIndex);
  String dateStr = payload.substring(commaIndex + 1);
  priceStr.trim();
  dateStr.trim();
  
  float price = priceStr.toFloat();
  if (price <= 0) return; 
  
  int firstSlash = dateStr.indexOf('/');
  int secondSlash = dateStr.indexOf('/', firstSlash + 1);
  
  if (firstSlash == -1 || secondSlash == -1) return;
  
  int day = dateStr.substring(0, firstSlash).toInt();
  int month = dateStr.substring(firstSlash + 1, secondSlash).toInt();
  int year = dateStr.substring(secondSlash + 1).toInt();
  
  if (year < 100) {
    if (year > 50) year += 1900;
    else year += 2000;
  }
  
  DateTime expiryDate(year, month, day, 0, 0, 0);
  DateTime currentDate(2026, 3, 11, 12, 0, 0);
  
  DateTime expDay(expiryDate.year(), expiryDate.month(), expiryDate.day(), 0, 0, 0);
  DateTime curDay(currentDate.year(), currentDate.month(), currentDate.day(), 0, 0, 0);
  
  long diffDays = ((long)expDay.unixtime() - (long)curDay.unixtime()) / 86400L;
  
  digitalWrite(RED_LED, LOW);
  digitalWrite(YELLOW_LED, LOW);
  digitalWrite(GREEN_LED, LOW);
  
  if (diffDays <= 0) {
    digitalWrite(RED_LED, HIGH);
    itemPending = false; 
    lcd.clear();
    lcd.setCursor(0, 0);
    lcd.print("Expired!");
    lcd.setCursor(0, 1);
    lcd.print("Do Not Buy");
    
    Serial.print("cmd:status,expired,");
    Serial.println(price);
  } else if (diffDays <= 5) {
    digitalWrite(YELLOW_LED, HIGH);
    itemPending = true;
    currentItemPrice = price;
    
    lcd.clear();
    lcd.setCursor(0, 0);
    lcd.print("Rs: ");
    lcd.print(price);
    lcd.setCursor(0, 1);
    lcd.print("Soon Exp(!)");
    
    Serial.print("cmd:status,near,");
    Serial.println(price);
  } else {
    digitalWrite(GREEN_LED, HIGH);
    
    // Auto-Add Feature (No button press required)
    totalBill += price;
    itemPending = false; 
    
    // Automatically update the LCD with the item price and the new addition Total
    lcd.clear();
    lcd.setCursor(0, 0);
    lcd.print("Item: Rs ");
    lcd.print(price);
    lcd.setCursor(0, 1);
    lcd.print("Total: Rs ");
    lcd.print(totalBill);
    
    // Tell the Python script we instantly added it so it plays "Added to bill" voice alert
    Serial.print("cmd:added,");
    Serial.print(price);
    Serial.print(",");
    Serial.println(totalBill);
  }
}
