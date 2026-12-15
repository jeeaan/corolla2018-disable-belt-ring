#!/usr/bin/env python3

import os
import sys
import time

import serial

PORTA = os.environ.get("OBD_PORT", "/dev/rfcomm0")
BAUD = int(os.environ.get("OBD_BAUD", "38400"))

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


def ler_ate_prompt(ser, timeout=1.5):
    """Le a resposta do ELM327 ate o prompt '>' (ou ate estourar o timeout)."""
    fim = time.monotonic() + timeout
    dados = bytearray()
    while time.monotonic() < fim:
        n = ser.in_waiting
        if n:
            dados.extend(ser.read(n))
            if b">" in dados:
                break
        else:
            time.sleep(0.05)
    return dados.decode(errors="replace")


def main():
    ultimo_erro = None
    for tentativa in range(1, 4):
        try:
            with serial.Serial(PORTA, BAUD, timeout=2) as ser:
                for cmd in comandos:
                    ser.reset_input_buffer()
                    ser.write((cmd + "\r").encode())

                    espera = 3.0 if cmd == "ATZ" else 1.5
                    resposta = ler_ate_prompt(ser, espera)

                    print(f"\nComando: {cmd}")
                    print(f"Resposta: {resposta.strip()}")
                return 0
        except (serial.SerialException, OSError) as e:
            ultimo_erro = e
            print(f"\nFalha na tentativa {tentativa}/3 em {PORTA}: {e}")
            if tentativa < 3:
                print("Reabrindo a conexao Bluetooth...")
                time.sleep(2)
    print("\nNao foi possivel comunicar com o ELM327.")
    print("Confira se o adaptador esta ligado/pareado e refaca:")
    print("  sudo rfcomm bind 0 00:10:CC:4F:36:03 1")
    print(f"Ultimo erro: {ultimo_erro}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
