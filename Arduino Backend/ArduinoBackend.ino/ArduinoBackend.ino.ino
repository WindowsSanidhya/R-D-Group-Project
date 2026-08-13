/*
    Smart Soil AI Controller
    Arduino Uno R3

    Soil Moisture Sensor:
        Signal -> A0

    Pump/Relay:
        Control -> D8

    USB Serial protocol:

        GET_MOISTURE
        START_PUMP
        STOP_PUMP
        SET_MODE:NORMAL
        SET_MODE:WATERING
        PING

    Arduino automatically shuts the pump off if the
    maximum watering time is exceeded.
*/

const int MOISTURE_PIN = A0;
const int PUMP_PIN = 8;

// Change these after calibrating your actual soil/sensor.
const int DRY_VALUE = 800;
const int WET_VALUE = 300;

// Absolute safety cutoff.
const unsigned long MAX_PUMP_RUNTIME = 30000UL; // 30 seconds

bool pumpRunning = false;
unsigned long pumpStartTime = 0;

String inputBuffer = "";

void setup() {
    Serial.begin(115200);

    pinMode(MOISTURE_PIN, INPUT);
    pinMode(PUMP_PIN, OUTPUT);

    digitalWrite(PUMP_PIN, LOW);

    delay(500);

    Serial.println("READY");
}

void loop() {

    readSerialCommands();

    // HARD SAFETY CUTOFF
    if (pumpRunning) {
        unsigned long runtime = millis() - pumpStartTime;

        if (runtime >= MAX_PUMP_RUNTIME) {
            stopPump();
            Serial.println("SAFETY_CUTOFF");
        }
    }
}

void readSerialCommands() {

    while (Serial.available() > 0) {

        char c = Serial.read();

        if (c == '\n') {

            inputBuffer.trim();

            if (inputBuffer.length() > 0) {
                processCommand(inputBuffer);
            }

            inputBuffer = "";
        }
        else {
            inputBuffer += c;
        }
    }
}

void processCommand(String command) {

    command.trim();

    if (command == "GET_MOISTURE") {

        sendMoisture();
    }

    else if (command == "START_PUMP") {

        startPump();
    }

    else if (command == "STOP_PUMP") {

        stopPump();
    }

    else if (command == "PING") {

        Serial.println("PONG");
    }

    else if (command == "STATUS") {

        sendStatus();
    }

    else {

        Serial.print("ERROR:UNKNOWN_COMMAND:");
        Serial.println(command);
    }
}

void sendMoisture() {

    int rawValue = analogRead(MOISTURE_PIN);

    int moisturePercent = convertToPercentage(rawValue);

    Serial.print("MOISTURE:");
    Serial.print(moisturePercent);

    Serial.print(":RAW:");
    Serial.println(rawValue);
}

int convertToPercentage(int rawValue) {

    // Sensor resistance/value decreases as soil gets wetter.
    int percentage = map(
        rawValue,
        DRY_VALUE,
        WET_VALUE,
        0,
        100
    );

    percentage = constrain(percentage, 0, 100);

    return percentage;
}

void startPump() {

    if (pumpRunning) {
        Serial.println("PUMP_ALREADY_ON");
        return;
    }

    digitalWrite(PUMP_PIN, HIGH);

    pumpRunning = true;
    pumpStartTime = millis();

    Serial.println("PUMP:ON");
}

void stopPump() {

    digitalWrite(PUMP_PIN, LOW);

    pumpRunning = false;

    Serial.println("PUMP:OFF");
}

void sendStatus() {

    Serial.print("STATUS:PUMP=");
    Serial.print(pumpRunning ? "ON" : "OFF");

    Serial.print(":MOISTURE=");

    int rawValue = analogRead(MOISTURE_PIN);
    int moisture = convertToPercentage(rawValue);

    Serial.println(moisture);
}