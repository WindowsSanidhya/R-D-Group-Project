import time
import threading

import serial
import serial.tools.list_ports

from flask import Flask, jsonify, send_from_directory


# ============================================================
# CONFIG
# ============================================================

SERIAL_BAUD = 115200


SERIAL_PORT = None

# Moisture below this value starts watering.
MINIMUM_MOISTURE = 35

# Moisture at or above this value stops watering.
TARGET_MOISTURE = 60

# How often the system checks moisture while in normal mode.
NORMAL_INTERVAL = 30

# How often the system checks moisture while watering.
WATERING_INTERVAL = 1


# ============================================================
# FLASK
# ============================================================

app = Flask(__name__, static_folder="frontend")


# ============================================================
# GLOBAL STATE
# ============================================================

arduino = None

state = {
    "connected": False,
    "moisture": None,
    "raw_moisture": None,
    "pump": False,
    "mode": "normal",

    
    "ai_decision": "WAITING",
    "ai_reason": "",

    "last_update": None,
    "error": None
}

state_lock = threading.Lock()

# Prevent multiple threads from accessing the Arduino
# serial connection at the same time.
serial_lock = threading.Lock()


# ============================================================
# SERIAL CONNECTION
# ============================================================

def find_arduino_port():

    if SERIAL_PORT:
        return SERIAL_PORT

    ports = serial.tools.list_ports.comports()

    for port in ports:

        description = port.description.lower()

        if (
            "arduino" in description
            or "usb serial" in description
            or "ch340" in description
            or "uno" in description
        ):
            return port.device

    return None


def connect_arduino():

    global arduino

    while True:

        try:

            # If already connected, don't create another connection.
            if arduino is not None and arduino.is_open:

                time.sleep(3)
                continue

            port = find_arduino_port()

            if not port:

                with state_lock:

                    state["connected"] = False
                    state["error"] = "Arduino not found"

                print(
                    "Arduino not found. "
                    "Server is still running. Retrying..."
                )

                time.sleep(3)
                continue

            print(
                f"Connecting to Arduino on {port}..."
            )

            new_arduino = serial.Serial(
                port,
                SERIAL_BAUD,
                timeout=2
            )

            time.sleep(2)

            arduino = new_arduino

            with state_lock:

                state["connected"] = True
                state["error"] = None

            print("Arduino connected.")

            # Start monitoring once Arduino is connected.
            monitoring_thread = threading.Thread(
                target=monitoring_loop,
                daemon=True
            )

            monitoring_thread.start()

            # Stay in this loop and monitor the connection.
            while arduino is not None and arduino.is_open:

                time.sleep(2)

            print(
                "Arduino disconnected. "
                "Searching again..."
            )

            with state_lock:

                state["connected"] = False
                state["pump"] = False
                state["error"] = "Arduino disconnected"

        except Exception as e:

            print(
                "Arduino connection error:",
                e
            )

            try:

                if arduino is not None and arduino.is_open:
                    arduino.close()

            except Exception:
                pass

            arduino = None

            with state_lock:

                state["connected"] = False
                state["pump"] = False
                state["error"] = str(e)

            time.sleep(3)


# ============================================================
# SERIAL COMMANDS
# ============================================================

def send_command(command):

    global arduino

    if arduino is None or not arduino.is_open:
        return None

    try:

        with serial_lock:

            arduino.reset_input_buffer()

            arduino.write(
                (command + "\n").encode("utf-8")
            )

            arduino.flush()

            response = arduino.readline().decode(
                "utf-8",
                errors="ignore"
            ).strip()

            return response

    except Exception as e:

        print(
            "Serial error:",
            e
        )

        try:

            arduino.close()

        except Exception:
            pass

        arduino = None

        with state_lock:

            state["connected"] = False
            state["pump"] = False
            state["error"] = str(e)

        return None


# ============================================================
# MOISTURE SENSOR
# ============================================================

def get_moisture():

    response = send_command(
        "GET_MOISTURE"
    )

    if not response:
        return None

    try:

        # Expected Arduino response:
        #
        # MOISTURE:42:RAW:512

        parts = response.split(":")

        if len(parts) != 4:
            return None

        if parts[0] != "MOISTURE":
            return None

        moisture = int(parts[1])
        raw = int(parts[3])

        with state_lock:

            state["moisture"] = moisture
            state["raw_moisture"] = raw
            state["last_update"] = time.time()

        return moisture

    except Exception as e:

        print(
            "Moisture parsing error:",
            e
        )

        return None


# ============================================================
# PUMP CONTROL
# ============================================================

def start_pump():

    response = send_command(
        "START_PUMP"
    )

    if response and (
        response == "PUMP:ON"
        or response == "PUMP_ALREADY_ON"
    ):

        with state_lock:
            state["pump"] = True

        return True

    return False


def stop_pump():

    response = send_command(
        "STOP_PUMP"
    )

    if response == "PUMP:OFF":

        with state_lock:
            state["pump"] = False

        return True

    return False


# ============================================================
# MOISTURE DECISION
# ============================================================

def decide_watering(moisture):

    if moisture < MINIMUM_MOISTURE:

        return (
            "WATER",
            f"Soil moisture is below "
            f"{MINIMUM_MOISTURE}%."
        )

    return (
        "NO_WATER",
        f"Soil moisture is at or above "
        f"{MINIMUM_MOISTURE}%."
    )


# ============================================================
# MONITORING
# ============================================================

def monitoring_loop():

    while True:

        try:

            # If Arduino disconnects, stop this monitoring
            # thread. The connection thread will restart it
            # when Arduino reconnects.
            if arduino is None or not arduino.is_open:

                return

            with state_lock:
                mode = state["mode"]

            moisture = get_moisture()

            if moisture is None:

                time.sleep(3)
                continue

            # ==================================================
            # NORMAL MODE
            # ==================================================

            if mode == "normal":

                print(
                    f"[NORMAL] Moisture: "
                    f"{moisture}%"
                )

                decision, reason = decide_watering(
                    moisture
                )

                with state_lock:

                    state["ai_decision"] = decision
                    state["ai_reason"] = reason

                if decision == "WATER":

                    print(
                        "Soil is dry. "
                        "Starting watering."
                    )

                    if start_pump():

                        with state_lock:
                            state["mode"] = "watering"

                else:

                    print(
                        "Soil moisture acceptable."
                    )

            # ==================================================
            # WATERING MODE
            # ==================================================

            elif mode == "watering":

                print(
                    f"[WATERING] Moisture: "
                    f"{moisture}%"
                )

                # Stop once target moisture is reached.
                if moisture >= TARGET_MOISTURE:

                    print(
                        "Target moisture reached."
                    )

                    stop_pump()

                    with state_lock:

                        state["mode"] = "normal"

                        state["ai_decision"] = "NO_WATER"

                        state["ai_reason"] = (
                            "Target moisture reached."
                        )

                else:

                    # Keep the pump running.
                    if not state["pump"]:

                        start_pump()

            with state_lock:
                current_mode = state["mode"]

            if current_mode == "watering":

                time.sleep(
                    WATERING_INTERVAL
                )

            else:

                time.sleep(
                    NORMAL_INTERVAL
                )

        except Exception as e:

            print(
                "Monitoring error:",
                e
            )

            time.sleep(3)


# ============================================================
# API
# ============================================================

@app.route("/api/state")
def api_state():

    with state_lock:

        return jsonify(state)


@app.route("/api/water", methods=["POST"])
def api_water():

    if not state["connected"]:

        return jsonify({
            "success": False,
            "error": "Arduino not connected"
        }), 503

    if start_pump():

        with state_lock:

            state["mode"] = "watering"

            state["ai_decision"] = "WATER"

            state["ai_reason"] = (
                "Manual watering activated."
            )

        return jsonify({
            "success": True
        })

    return jsonify({
        "success": False,
        "error": "Failed to start pump"
    }), 500


@app.route("/api/stop", methods=["POST"])
def api_stop():

    if not state["connected"]:

        return jsonify({
            "success": False,
            "error": "Arduino not connected"
        }), 503

    if stop_pump():

        with state_lock:

            state["mode"] = "normal"

            state["ai_decision"] = "NO_WATER"

            state["ai_reason"] = (
                "Pump manually stopped."
            )

        return jsonify({
            "success": True
        })

    return jsonify({
        "success": False,
        "error": "Failed to stop pump"
    }), 500


# ============================================================
# FRONTEND
# ============================================================

@app.route("/")
def index():

    return send_from_directory(
        "frontend",
        "index.html"
    )


# ============================================================
# START
# ============================================================

if __name__ == "__main__":

    # Arduino connection happens in the background.
    # Flask starts immediately.
    connection_thread = threading.Thread(
        target=connect_arduino,
        daemon=True
    )

    connection_thread.start()

    print(
        "Starting Soil Intelligence server..."
    )

    print(
        "Dashboard: "
        "http://127.0.0.1:5000/"
    )

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )
