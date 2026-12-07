#include <Arduino.h>
#include <WiFi.h>
#include <esp_now.h>
constexpr int MODE_BUTTON=4, BRIGHT_BUTTON=5, STATUS=6;
struct Packet { uint8_t mode; uint8_t brightness; uint8_t sequence; };
Packet packet{0,64,0};
uint8_t broadcast[] = {0xff,0xff,0xff,0xff,0xff,0xff};
void setup() {
  pinMode(MODE_BUTTON,INPUT_PULLUP); pinMode(BRIGHT_BUTTON,INPUT_PULLUP);
  pinMode(STATUS,OUTPUT); WiFi.mode(WIFI_STA);
  if(esp_now_init()!=ESP_OK) return;
  esp_now_peer_info_t peer{}; memcpy(peer.peer_addr,broadcast,6); peer.channel=0;
  peer.encrypt=false; esp_now_add_peer(&peer);
}
void loop() {
  static uint32_t last=0; static bool oldMode=true,oldBright=true;
  bool mode=digitalRead(MODE_BUTTON), bright=digitalRead(BRIGHT_BUTTON);
  if(millis()-last>180 && ((!mode && oldMode) || (!bright && oldBright))) {
    if(!mode && oldMode) packet.mode=(packet.mode+1)%3;
    if(!bright && oldBright) packet.brightness=packet.brightness>=240?32:packet.brightness+32;
    packet.sequence++; esp_now_send(broadcast,reinterpret_cast<uint8_t*>(&packet),sizeof(packet));
    digitalWrite(STATUS,!digitalRead(STATUS)); last=millis();
  }
  oldMode=mode;oldBright=bright;
  delay(8);
}
