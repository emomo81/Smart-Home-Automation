/* XIAO ESP32-S3 SENSE = USB microphone for the Orange Pi
 * Board: XIAO_ESP32S3  (Arduino IDE -> esp32 by Espressif core)
 * Mic:   onboard PDM mic (CLK = GPIO42, DATA = GPIO41)
 *
 * Protocol (plain serial, USB-C):
 *   Pi sends:  r
 *   XIAO answers: "START 128000\n"  then exactly 128000 bytes of raw PCM
 *                 (16 kHz, mono, 16-bit LE = 4 seconds)  then "\nEND\n"
 *
 * Test from a laptop serial monitor: send r, watch bytes flow.
 */
#include "PDM.h"

constexpr uint32_t RATE      = 16000;
constexpr uint32_t SECONDS   = 4;
constexpr uint32_t N_SAMPLES = RATE * SECONDS;      // 64000
constexpr uint32_t N_BYTES   = N_SAMPLES * 2;       // 128000

volatile bool     recording    = false;
volatile uint32_t sentSamples  = 0;
short             samples[256];                      // 512-byte PDM chunks

void onPDMdata() {
  int bytes = PDM.available();
  if (bytes <= 0) return;
  int want = bytes < (int)sizeof(samples) ? bytes : (int)sizeof(samples);
  int got  = PDM.read(samples, want);                // bytes actually read
  if (!recording) return;
  uint32_t remain = N_SAMPLES - sentSamples;         // samples still needed
  uint32_t take   = (uint32_t)got / 2;               // 2 bytes per sample
  if (take > remain) take = remain;
  if (take == 0) return;
  Serial.write((uint8_t*)samples, take * 2);
  sentSamples += take;
  if (sentSamples >= N_SAMPLES) {
    recording = false;
    Serial.print("\nEND\n");
  }
}

void setup() {
  Serial.begin(115200);
  PDM.setPins(42, 41);          // XIAO ESP32S3 Sense mic pins (delete this line if your core errors on it)
  PDM.onReceive(onPDMdata);
  PDM.setGain(25);
  PDM.begin(1, RATE);
}

void loop() {
  if (Serial.available()) {
    char c = Serial.read();
    if (c == 'r') {
      sentSamples = 0;
      recording   = true;
      Serial.print("START ");
      Serial.print(N_BYTES);
      Serial.print("\n");
    } else if (c == 's') {
      recording = false;
    }
  }
}
