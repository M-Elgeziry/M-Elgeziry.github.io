# ESE 2150 Lab 9, Part C peripheral (CircuitPython) - faster version.
# Sends ONE short line per sample over Bluetooth:  "voltage,time_ms\n"
# (the original sent 3 separate messages per sample, which overloaded the
#  Bluetooth link and caused gaps where R-peaks were lost).
# Original course file is kept as code_original.py.
import time
import board
import analogio
from adafruit_ble import BLERadio
from adafruit_ble.advertising.standard import ProvideServicesAdvertisement
from adafruit_ble.services.nordic import UARTService

ble = BLERadio()
uart_server = UARTService()
advertisement = ProvideServicesAdvertisement(uart_server)

ecg_in = analogio.AnalogIn(board.A0)   # amplifier output VOUT -> A0
SAMPLE_PERIOD_S = 0.004                # ~250 samples/s target


def get_voltage(pin):
    return (pin.value * 3.3) / 65536


while True:
    ble.start_advertising(advertisement)
    while not ble.connected:
        pass
    ble.stop_advertising()

    while ble.connected:
        v = get_voltage(ecg_in)
        t_ms = time.monotonic_ns() // 1_000_000
        uart_server.write("{:.4f},{}\n".format(v, t_ms))   # <= 20 bytes = 1 BLE packet
        time.sleep(SAMPLE_PERIOD_S)
