#pragma once
#define WIFI_STA 1
#define WIFI_SCAN_RUNNING (-1)
struct WiFiStub {
  void mode(int) {}
  int scanNetworks(bool async = false) { return 0; }
  int scanComplete() { return 0; }
  void scanDelete() {}
};
extern WiFiStub WiFi;
