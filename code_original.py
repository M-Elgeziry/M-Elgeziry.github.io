# SPDX-FileCopyrightText: 2022 Kattni Rembor for Adafruit Industries
# SPDX-License-Identifier: MIT

import time
import board
import analogio
from adafruit_ble import BLERadio
from adafruit_ble.advertising.standard import ProvideServicesAdvertisement
from adafruit_ble.services.nordic import UARTService

ble = BLERadio()
uart_server = UARTService()
advertisement = ProvideServicesAdvertisement(uart_server)

ecg_in = analogio.AnalogIn(board.A0)


# Arbitrary packet header to know when a new data sample/packet is received
packet_header = "ESE 2150";

# Helper function to convert ADC output to voltage    
def get_voltage(pin):
    return (pin.value * 3.3) / 65536

# Helper function to convert LM34 voltage to temperature
def voltage_to_temp(voltage):
    return (voltage) / 0.01


while True:
    # Advertise when not connected.
    ble.start_advertising(advertisement)
    while not ble.connected:
        pass
    ble.stop_advertising()

    while ble.connected:   
        ecg = get_voltage(ecg_in)
        data_packet = [packet_header, ecg] 
        data_packet.append(time.monotonic())
        print(data_packet)
        for elem in data_packet:
            uart_server.write("{}".format(elem))
        time.sleep(0.001)
