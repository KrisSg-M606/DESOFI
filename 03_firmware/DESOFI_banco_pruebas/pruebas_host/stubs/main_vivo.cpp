// main() del firmware en modo «vivo» (tiempo real, entrada por stdin)
#include <unistd.h>
void setup();
void loop();
int main() {
  setup();
  for (;;) {
    loop();
    usleep(1000);
  }
}
