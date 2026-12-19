/*
  Cold Chain – ESP8266 + DHT11 -> HTTP POST JSON -> API Django (local ou hébergée)
  Carte : NodeMCU 1.0 (ESP-12E Module) | Moniteur série : 115200 bauds
  Bibliothèques : "DHT sensor library" (Adafruit) + "Adafruit Unified Sensor"

  Câblage DHT11 : VCC -> 3V3 | GND -> GND | DATA -> D1
*/
#include <ESP8266WiFi.h>
#include <ESP8266HTTPClient.h>
#include <WiFiClient.h>
#include <WiFiClientSecureBearSSL.h>
#include <DHT.h>

// ===================== A MODIFIER =====================
const char* WIFI_SSID     = "NOM_DU_WIFI";
const char* WIFI_PASSWORD = "MOT_DE_PASSE";
const char* SERVER_URL    = "http://172.20.10.2:8000/api/post";


// Même valeur que API_KEY dans le fichier .env du serveur (laisser "" si pas de clé)
const char* API_KEY       = "";
// ======================================================

#define DHTPIN D1
#define DHTTYPE DHT11
DHT dht(DHTPIN, DHTTYPE);

const unsigned long SEND_INTERVAL_MS = 10000;   // une mesure toutes les 10 s
unsigned long lastSend = 0;

void connectWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("\nConnexion WiFi: ");
  Serial.println(WIFI_SSID);
  int tries = 0;
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
    if (++tries > 60) {                       // ~30 s
      Serial.println("\nWiFi timeout -> reboot");
      ESP.restart();
    }
  }
  Serial.println("\nWiFi connecte");
  Serial.print("IP ESP8266 : ");
  Serial.println(WiFi.localIP());
}

bool readDHT(float &t, float &h) {
  for (int i = 0; i < 5; i++) {               // jusqu'à 5 essais (DHT11 parfois capricieux)
    h = dht.readHumidity();
    t = dht.readTemperature();
    if (!isnan(t) && !isnan(h)) return true;
    delay(2100);
  }
  return false;
}

void sendMeasure(float t, float h) {
  String json = "{\"temp\":" + String(t, 1) + ",\"hum\":" + String(h, 1) + "}";
  Serial.println("JSON envoye : " + json);
  Serial.flush();

  HTTPClient http;
  bool https = String(SERVER_URL).startsWith("https");
  WiFiClient client;
  std::unique_ptr<BearSSL::WiFiClientSecure> secureClient(new BearSSL::WiFiClientSecure);

  if (https) {
    secureClient->setInsecure();              // pas de vérification du certificat (TP)
    http.begin(*secureClient, SERVER_URL);
  } else {
    http.begin(client, SERVER_URL);
  }
  http.addHeader("Content-Type", "application/json");
  if (strlen(API_KEY) > 0) http.addHeader("X-API-KEY", API_KEY);
  http.setTimeout(15000);

  int code = http.POST(json);
  Serial.print("Code HTTP : ");
  Serial.println(code);                       // 201 = mesure enregistrée
  if (code > 0) Serial.println("Reponse : " + http.getString());
  else Serial.println("Erreur connexion : " + http.errorToString(code));
  http.end();
}

void setup() {
  Serial.begin(115200);
  delay(200);
  dht.begin();
  connectWiFi();
  WiFi.setSleepMode(WIFI_NONE_SLEEP);
  delay(2000);
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) connectWiFi();

  if (millis() - lastSend >= SEND_INTERVAL_MS || lastSend == 0) {
    lastSend = millis();
    float t, h;
    if (!readDHT(t, h)) {
      Serial.println("Erreur lecture DHT11");
      return;
    }
    sendMeasure(t, h);
    Serial.println("------------------------------");
  }
  delay(50);
}
