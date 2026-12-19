/*
  Variante MQTT (TP Mosquitto) – utilisation LOCALE uniquement
  ESP8266 publie sur  sensors/esp8266-001/dht11  et écoute  devices/esp8266-001/cmd/led
  Côté PC : Mosquitto + "python manage.py mqtt_subscriber" + MQTT_ENABLED=1 dans .env
  Bibliothèques : PubSubClient (Nick O'Leary), DHT sensor library (Adafruit)
*/
#include <ESP8266WiFi.h>
#include <PubSubClient.h>
#include <DHT.h>

// ===================== A MODIFIER =====================
const char* ssid = "NOM_DU_WIFI";               // Wi-Fi 2,4 GHz, le même que le PC
const char* password = "MOT_DE_PASSE";
const char* mqtt_server = "IP_DU_PC";           // ex. 192.168.43.3 (ipconfig)
// ======================================================
const int mqtt_port = 1883;

const char* topic_pub = "sensors/esp8266-001/dht11";
const char* topic_led = "devices/esp8266-001/cmd/led";

#define DHTPIN D1
#define DHTTYPE DHT11
#define LED_PIN LED_BUILTIN   // D4 / GPIO2, active LOW

WiFiClient espClient;
PubSubClient client(espClient);
DHT dht(DHTPIN, DHTTYPE);

unsigned long lastSend = 0;
const unsigned long SEND_INTERVAL_MS = 5000;

void setup_wifi() {
  delay(10);
  Serial.print("\nConnexion WiFi: ");
  Serial.println(ssid);
  WiFi.mode(WIFI_STA);
  WiFi.begin(ssid, password);
  int tries = 0;
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
    if (++tries > 60) { Serial.println("\nWiFi timeout -> reboot"); ESP.restart(); }
  }
  Serial.println("\nWiFi connecte");
  Serial.print("IP ESP8266 : ");
  Serial.println(WiFi.localIP());
  Serial.print("Test TCP 1883 vers broker... ");
  WiFiClient testClient;
  if (testClient.connect(mqtt_server, mqtt_port)) { Serial.println("OK"); testClient.stop(); }
  else Serial.println("ECHEC (port 1883 inaccessible)");
}

void callback(char* topic, byte* payload, unsigned int length) {
  String message;
  for (unsigned int i = 0; i < length; i++) message += (char)payload[i];
  message.trim();
  message.toUpperCase();
  Serial.print("MQTT recu | ");
  Serial.print(topic);
  Serial.print(" | ");
  Serial.println(message);
  if (String(topic) == topic_led) {
    if (message == "ON")  { digitalWrite(LED_PIN, LOW);  Serial.println("=> LED ALLUMEE"); }
    else if (message == "OFF") { digitalWrite(LED_PIN, HIGH); Serial.println("=> LED ETEINTE"); }
  }
}

void reconnect_mqtt() {
  while (!client.connected()) {
    Serial.print("Connexion MQTT... ");
    String clientId = "ESP8266-DHT-" + String(ESP.getChipId(), HEX);
    if (client.connect(clientId.c_str())) {
      Serial.println("OK");
      client.subscribe(topic_led);
      Serial.print("Abonne au topic LED: ");
      Serial.println(topic_led);
    } else {
      Serial.print("ECHEC rc=");
      Serial.print(client.state());
      Serial.println(" -> retry 2s");
      delay(2000);
    }
  }
}

void setup() {
  Serial.begin(115200);
  delay(200);
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, HIGH);
  dht.begin();
  setup_wifi();
  client.setServer(mqtt_server, mqtt_port);
  client.setCallback(callback);
  reconnect_mqtt();
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) setup_wifi();
  if (!client.connected()) reconnect_mqtt();
  client.loop();

  if (millis() - lastSend >= SEND_INTERVAL_MS) {
    lastSend = millis();
    float h = dht.readHumidity();
    float t = dht.readTemperature();
    if (isnan(h) || isnan(t)) { Serial.println("Erreur lecture DHT11"); return; }
    char payload[80];
    snprintf(payload, sizeof(payload), "{\"temperature\":%.1f,\"humidity\":%.1f}", t, h);
    bool ok = client.publish(topic_pub, payload);
    Serial.print("Publie vers ");
    Serial.print(topic_pub);
    Serial.print(" : ");
    Serial.print(payload);
    Serial.println(ok ? " | OK" : " | ECHEC");
  }
  yield();
}
