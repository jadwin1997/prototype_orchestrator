#include <Arduino.h>
#include <WiFi.h>
#include <esp_now.h>
#include <Adafruit_NeoPixel.h>

// Power only a short 3.3V-compatible strip from the onboard regulator;
// external 5V strips need an appropriately rated supply and a logic shifter.
constexpr int LED_DATA=4, BUZZER=5, STATUS=6;
Adafruit_NeoPixel strip(8, LED_DATA, NEO_GRB + NEO_KHZ800);
struct Packet { uint8_t mode; uint8_t brightness; uint8_t sequence; };
volatile uint8_t requestedMode=0, requestedBrightness=64;
void onReceive(const esp_now_recv_info_t*, const uint8_t* data, int len) {
  if(len != sizeof(Packet)) return;
  Packet pkt; memcpy(&pkt,data,sizeof(pkt));
  requestedMode=pkt.mode%3; requestedBrightness=pkt.brightness;
}
void setup() {
  pinMode(LED_DATA,OUTPUT); pinMode(BUZZER,OUTPUT); pinMode(STATUS,OUTPUT);
  strip.begin(); strip.show();
  WiFi.mode(WIFI_STA);
  if(esp_now_init()==ESP_OK) esp_now_register_recv_cb(onReceive);
}
void loop() {
  static uint32_t prev=0; static bool state=false;
  uint32_t now=millis(); uint8_t mode=requestedMode;
  int interval=mode==0 ? 500 : mode==1 ? 120 : 35;
  if(now-prev>=uint32_t(interval)) { prev=now; state=!state; digitalWrite(STATUS,state); }
  strip.setBrightness(requestedBrightness);
  for(int i=0;i<strip.numPixels();++i) {
    uint8_t hue=uint8_t((now/20+i*20)%255);
    strip.setPixelColor(i,(mode==0 || state) ? strip.ColorHSV(uint16_t(hue)*256,220,255) : 0);
  }
  strip.show();
  digitalWrite(BUZZER, mode==2 && state && requestedBrightness>200);
}
