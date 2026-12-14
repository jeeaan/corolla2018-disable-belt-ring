#!/usr/bin/env python3

import serial
import time
import os

PORTA = os.environ.get("OBD_PORT", "/dev/rfcomm0")
BAUD = 38400

comandos = [
    "ATZ",
    "ATI",
    "ATDP",
    "ATDPN",
    "ATE0",
    "ATL0",
    "ATSP6",
    "ATSH 7C0",
]

with serial.Serial(PORTA, BAUD, timeout=2) as ser:
    for cmd in comandos:
        ser.reset_input_buffer()
        ser.write((cmd + "\r").encode())

        time.sleep(1)

        resposta = ser.read_all().decode(
            errors="replace"
        )

        print(f"\nComando: {cmd}")
        print(f"Resposta: {resposta.strip()}")

