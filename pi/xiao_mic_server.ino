/*
 * MOMO MIC SERVER - XIAO ESP32S3 Sense  (based on the user's VERIFIED test sketch)
 * Records to PSRAM, serves the WAV over WiFi - and can RE-RECORD on demand:
 *     GET /record   -> records fresh (blocks RECORD_TIME seconds, then replies OK)
 *     GET /rec.wav  -> downloads the latest recording
 *     GET /         -> info page
 * The Pi:  MOMO_MIC_URL=http://<xiao-ip> python3 demo_agent.py --voice
 * (serial monitor shows the IP at boot)
 *
 * Only changes vs the verified test sketch:
 *   - recording wrapped in do_record(), callable from an HTTP route
 *   - RECORD_TIME 20 -> 8 (snappier commands; buffer math is parameterized)
 *   - / and /record routes added. Everything else identical.
 */

#include <I2S.h>
#include <WiFi.h>
#include <WebServer.h>

const char* WIFI_SSID     = "Mocodex19-2G";   // your network
const char* WIFI_PASSWORD = "Mocodex18";

#define RECORD_TIME   8   // seconds per command (20 in the test sketch; 8 = snappy)
#define SAMPLE_RATE   16000U
#define SAMPLE_BITS   16
#define WAV_HEADER_SIZE 44
#define VOLUME_GAIN   2

WebServer server(80);
uint8_t *rec_buffer = NULL;
uint32_t record_size = (SAMPLE_RATE * SAMPLE_BITS / 8) * RECORD_TIME;
uint32_t sample_size = 0;
uint32_t rec_count = 0;

void generate_wav_header(uint8_t *wav_header, uint32_t wav_size, uint32_t sample_rate) {
  uint32_t file_size = wav_size + WAV_HEADER_SIZE - 8;
  uint32_t byte_rate = SAMPLE_RATE * SAMPLE_BITS / 8;
  const uint8_t set_wav_header[] = {
    'R', 'I', 'F', 'F',
    file_size, file_size >> 8, file_size >> 16, file_size >> 24,
    'W', 'A', 'V', 'E',
    'f', 'm', 't', ' ',
    0x10, 0x00, 0x00, 0x00,
    0x01, 0x00,
    0x01, 0x00,
    sample_rate, sample_rate >> 8, sample_rate >> 16, sample_rate >> 24,
    byte_rate, byte_rate >> 8, byte_rate >> 16, byte_rate >> 24,
    0x02, 0x00,
    0x10, 0x00,
    'd', 'a', 't', 'a',
    wav_size, wav_size >> 8, wav_size >> 16, wav_size >> 24,
  };
  memcpy(wav_header, set_wav_header, sizeof(set_wav_header));
}

void do_record() {
  Serial.println("Recording now...");
  sample_size = 0;
  esp_i2s::i2s_read(esp_i2s::I2S_NUM_0, rec_buffer, record_size, &sample_size, portMAX_DELAY);
  if (sample_size == 0) {
    Serial.println("Record Failed!");
    return;
  }
  for (uint32_t i = 0; i < sample_size; i += 2) {
    int16_t *s = (int16_t *)(rec_buffer + i);
    *s = (int16_t)(*s << VOLUME_GAIN);
  }
  rec_count++;
  Serial.printf("Recorded %u bytes (take #%u)\n", sample_size, rec_count);
}

void handleWav() {
  WiFiClient client = server.client();
  uint8_t header[WAV_HEADER_SIZE];
  generate_wav_header(header, sample_size, SAMPLE_RATE);

  client.print("HTTP/1.1 200 OK\r\n");
  client.print("Content-Type: audio/wav\r\n");
  client.print("Content-Disposition: attachment; filename=\"momo_mic.wav\"\r\n");
  client.print("Content-Length: ");
  client.print(WAV_HEADER_SIZE + sample_size);
  client.print("\r\nConnection: close\r\n\r\n");

  client.write(header, WAV_HEADER_SIZE);

  uint32_t sent = 0;
  while (sent < sample_size) {
    uint32_t chunk = min((uint32_t)1024, sample_size - sent);
    client.write(rec_buffer + sent, chunk);
    sent += chunk;
    yield();
  }
  client.stop();
}

void handleRecord() {
  do_record();                               // blocks ~RECORD_TIME s, then answers
  if (sample_size == 0) {
    server.send(500, "text/plain", "record failed");
    return;
  }
  server.send(200, "text/plain", "OK " + String(sample_size) + " bytes, take " + String(rec_count));
}

void handleRoot() {
  String html = "<html><body><h3>Momo mic server</h3>"
                "<p><a href=\"/record\">/record</a> - record fresh (" +
                String(RECORD_TIME) + " s)</p>"
                "<p><a href=\"/rec.wav\">/rec.wav</a> - download last take</p>"
                "<p>takes served: " + String(rec_count) + "</p></body></html>";
  server.send(200, "text/html", html);
}

void setup() {
  Serial.begin(115200);
  while (!Serial) ;

  I2S.setAllPins(-1, 42, 41, -1, -1);
  if (!I2S.begin(PDM_MONO_MODE, SAMPLE_RATE, SAMPLE_BITS)) {
    Serial.println("Failed to initialize I2S!");
    while (1) ;
  }

  rec_buffer = (uint8_t *)ps_malloc(record_size);
  if (rec_buffer == NULL) {
    Serial.println("malloc failed! Enable OPI PSRAM in Tools menu.");
    while (1) ;
  }

  do_record();                               // boot take (proof of life)

  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Connecting to WiFi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  Serial.print("MOMO MIC URL: http://");
  Serial.print(WiFi.localIP());              // <- the Pi needs THIS address
  Serial.println("  (set MOMO_MIC_URL to it)");

  server.on("/", handleRoot);
  server.on("/record", handleRecord);
  server.on("/rec.wav", handleWav);
  server.begin();
}

void loop() {
  server.handleClient();
}
