import time
import threading
import serial
import serial.tools.list_ports

from flask import Flask, jsonify, send_from_directory


# ============================================================
# CONFIG
# ============================================================

BAUD_RATE = 115200

MINIMUM_MOISTURE = 65
TARGET_MOISTURE = 65
MAX_WATERING_TIME = 30


app = Flask(__name__)


# ============================================================
# STATE
# ============================================================

state = {
    "connected": False,
    "moisture": 0,
    "raw_moisture": 0,
    "pump": False,
    "mode": "normal",
    "ai_decision": "WAITING",
    "ai_reason": "Waiting for sensor data..."
}


arduino = None
serial_lock = threading.Lock()
watering_started = None


# ============================================================
# FIND ARDUINO
# ============================================================

def find_arduino():
    global arduino

    while True:
        for port in serial.tools.list_ports.comports():
            try:
                print("[CONNECT] Checking", port.device)

                ser = serial.Serial(
                    port.device,
                    BAUD_RATE,
                    timeout=2
                )

                time.sleep(3)

                ser.reset_input_buffer()

                ser.write(b"PING\n")
                ser.flush()

                reply = (
                    ser.readline()
                    .decode(errors="ignore")
                    .strip()
                )

                print("[CONNECT] Reply:", reply)

                if reply == "PONG":
                    arduino = ser
                    state["connected"] = True

                    print("[CONNECT] Arduino connected")
                    return

                ser.close()

            except Exception as e:
                print("[CONNECT ERROR]", e)

        print("[CONNECT] Waiting for Arduino...")
        time.sleep(3)


# ============================================================
# SERIAL COMMAND
# ============================================================

def serial_command(command):
    global arduino

    if arduino is None:
        return None

    try:
        with serial_lock:

            arduino.reset_input_buffer()

            print("--------------------------")
            print("SERIAL COMMAND:", command)
            print("Sending...")

            arduino.write(
                (command + "\n").encode()
            )

            arduino.flush()

            response = (
                arduino.readline()
                .decode(errors="ignore")
                .strip()
            )

            print("Arduino response:", response)
            print("--------------------------")

            return response

    except Exception as e:
        print("SERIAL ERROR:", e)

        state["connected"] = False
        arduino = None

        return None


# ============================================================
# SENSOR AI
# ============================================================

def read_sensor():
    global watering_started

    raw = serial_command("GET_MOISTURE")

    if raw is None:
        return

    try:
        raw_value = int(raw)

        moisture = int(
            ((950 - raw_value) / (950 - 250)) * 100
        )

        moisture = max(
            0,
            min(100, moisture)
        )

        state["raw_moisture"] = raw_value
        state["moisture"] = moisture

        print("[AI] Moisture:", moisture, "%")


        if moisture < MINIMUM_MOISTURE:

            state["ai_decision"] = "WATER"

            if not state["pump"]:

                result = serial_command(
                    "START_PUMP"
                )

                if result == "PUMP_STARTED":
                    state["pump"] = True
                    watering_started = time.time()


        elif moisture >= TARGET_MOISTURE:

            state["ai_decision"] = "DO_NOT_WATER"

            if state["pump"]:

                serial_command(
                    "STOP_PUMP"
                )

                state["pump"] = False


        else:

            state["ai_decision"] = "MONITOR"


    except Exception:
        print("Invalid moisture:", raw)



def sensor_loop():

    while True:

        if state["connected"]:
            read_sensor()

        time.sleep(2)


# ============================================================
# WEB
# ============================================================

@app.route("/")
def index():

    return send_from_directory(
        ".",
        "index.html"
    )


@app.route("/api/state")
def api_state():

    return jsonify(state)



@app.post("/api/water")
def water():

    global watering_started

    print("\n========== BUTTON CLICK ==========")
    print("Start watering pressed")

    result = serial_command(
        "START_PUMP"
    )

    if result == "PUMP_STARTED":

        print("SUCCESS: Pump ON")

        state["pump"] = True
        state["mode"] = "manual"

        watering_started = time.time()

    else:

        print("FAILED: Pump command rejected")


    return jsonify(
        {
            "sent": "START_PUMP",
            "response": result
        }
    )



@app.post("/api/stop")
def stop():

    global watering_started

    print("Stop pressed")

    result = serial_command(
        "STOP_PUMP"
    )

    state["pump"] = False
    watering_started = None


    return jsonify(
        {
            "sent": "STOP_PUMP",
            "response": result
        }
    )


# ============================================================
# START
# ============================================================

if __name__ == "__main__":

    threading.Thread(
        target=find_arduino,
        daemon=True
    ).start()


    threading.Thread(
        target=sensor_loop,
        daemon=True
    ).start()


    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False
    )
