/*
    Smart Soil AI Controller
    Arduino Uno R3

    Soil Moisture:
        VCC -> 5V
        GND -> GND
        SIG -> A0

    Relay:
        IN -> D8
        VCC -> 5V
        GND -> GND

    Relay type:
        HIGH level trigger

    Commands:

        PING
        GET_MOISTURE
        START_PUMP
        STOP_PUMP
*/


// ===============================
// PINS
// ===============================

const byte MOISTURE_PIN = A0;
const byte RELAY_PIN = 8;


// HIGH trigger relay
const byte RELAY_ON  = HIGH;
const byte RELAY_OFF = LOW;



// ===============================
// SETTINGS
// ===============================

const unsigned long MAX_WATER_TIME = 60000; // 60 seconds

const unsigned long MIN_RUN_TIME = 10000;   // minimum 10 sec run

const byte START_RETRIES = 3;

const unsigned long RETRY_DELAY = 500;



// ===============================
// STATE
// ===============================

bool pumpRunning = false;

unsigned long wateringStart = 0;



// ===============================
// SETUP
// ===============================

void setup()
{

    digitalWrite(
        RELAY_PIN,
        RELAY_OFF
    );


    pinMode(
        RELAY_PIN,
        OUTPUT
    );


    digitalWrite(
        RELAY_PIN,
        RELAY_OFF
    );


    Serial.begin(115200);

    Serial.setTimeout(1000);


    delay(500);


    Serial.println("READY");

}



// ===============================
// LOOP
// ===============================

void loop()
{

    handleSerial();



    if(
        pumpRunning &&
        millis() - wateringStart >= MAX_WATER_TIME
    )
    {

        stopPump();

        Serial.println(
            "AUTO_STOP"
        );

    }

}



// ===============================
// SERIAL HANDLER
// ===============================

void handleSerial()
{

    if(!Serial.available())
        return;


    String command =
        Serial.readStringUntil('\n');


    command.trim();



    if(command == "PING")
    {

        Serial.println("PONG");

    }


    else if(command == "GET_MOISTURE")
    {

        Serial.println(
            analogRead(MOISTURE_PIN)
        );

    }


    else if(command == "START_PUMP")
    {

        if(!pumpRunning)
        {
            startPump();

            Serial.println(
                "PUMP_STARTED"
            );
        }
        else
        {
            Serial.println(
                "PUMP_ALREADY_RUNNING"
            );
        }

    }


    else if(command == "STOP_PUMP")
    {

        stopPump();

        Serial.println(
            "PUMP_STOPPED"
        );

    }


    else
    {

        Serial.print(
            "UNKNOWN_COMMAND:"
        );

        Serial.println(
            command
        );

    }

}



// ===============================
// PUMP START
// ===============================

void startPump()
{

    Serial.println(
        "STARTING_PUMP"
    );


    for(byte i = 0; i < START_RETRIES; i++)
    {

        digitalWrite(
            RELAY_PIN,
            RELAY_ON
        );


        delay(RETRY_DELAY);


        digitalWrite(
            RELAY_PIN,
            RELAY_OFF
        );


        delay(RETRY_DELAY);

    }



    // Final continuous ON

    digitalWrite(
        RELAY_PIN,
        RELAY_ON
    );


    pumpRunning = true;


    wateringStart =
        millis();


    Serial.println(
        "PUMP_ON"
    );

}



// ===============================
// PUMP STOP
// ===============================

void stopPump()
{

    // Prevent instant shutdown
    if(
        pumpRunning &&
        millis() - wateringStart < MIN_RUN_TIME
    )
    {
        return;
    }


    digitalWrite(
        RELAY_PIN,
        RELAY_OFF
    );


    pumpRunning = false;


    Serial.println(
        "PUMP_OFF"
    );

}