#include <SPI.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ILI9341.h>
#include <Arduino_RouterBridge.h> // Official App Lab RPC Library

#define TFT_CS   10
#define TFT_DC   9
#define TFT_RST  8

Adafruit_ILI9341 tft = Adafruit_ILI9341(TFT_CS, TFT_DC, TFT_RST);

// Helper to draw text on the LCD
void drawMessage(uint16_t bgColor, String line1, String line2) {
  tft.fillScreen(bgColor);
  tft.setTextColor(ILI9341_WHITE);
  tft.setTextSize(3);
  tft.setCursor(20, 60);
  tft.println(line1);
  tft.setTextSize(2);
  tft.setCursor(20, 120);
  tft.println(line2);
}

// ---------------------------------------------------------
// The RPC callback function exposed to Python
// ---------------------------------------------------------
bool update_display(String command, String payload) {
  if (command == "MATCH") {
    drawMessage(ILI9341_DARKGREEN, "MATCH FOUND!", payload);
  } else if (command == "SPOOF") {
    drawMessage(ILI9341_RED, "SPOOF DETECTED", "Liveness Failed");
  } else if (command == "UNKNOWN") {
    drawMessage(ILI9341_ORANGE, "UNKNOWN USER", "Access Denied");
  } else if (command == "COOLDOWN") {
    drawMessage(ILI9341_MAROON, "COOLDOWN", "Wait " + payload + " sec");
  }
  return true;
}

void setup() {
  tft.begin();
  tft.setRotation(1);
  drawMessage(ILI9341_BLUE, "SYSTEM ACTIVE", "Waiting for face...");

  // Initialize the official bridge
  Bridge.begin();
  
  // Register the C++ function so Python can call it over the RPC layer
  Bridge.provide("update_display", update_display);
}

void loop() {
  // The Bridge handles incoming RPC calls automatically in the background
  delay(10); 
}