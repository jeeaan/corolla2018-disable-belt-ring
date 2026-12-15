#!/usr/bin/env python3
"""Menu para ler/alterar o bipe (ring) do cinto - Toyota Corolla 2018.

Comunicacao com o painel (Combination Meter, endereco 7C0) via ELM327:

    21 A7       -> le a configuracao atual   (resposta esperada: 61 A7 XX)
    3B A7 XX    -> grava a configuracao      (resposta esperada: 7B A7)

Byte de configuracao (conforme a tabela do guia):
    0x80 (bit 7) -> ring do MOTORISTA ativado
    0x40 (bit 6) -> ring do PASSAGEIRO ativado

Exemplos: C0 = ambos ligados | 80 = so motorista | 40 = so passageiro | 00 = ambos off.

O script faz leitura-modificacao-gravacao: altera apenas o bit do lado escolhido
e preserva os demais bits do byte.
"""

import os
import sys
import time
from datetime import datetime

import serial

PORTA = os.environ.get("OBD_PORT", "/dev/rfcomm0")
BAUD = int(os.environ.get("OBD_BAUD", "38400"))

BIT_MOTORISTA = 0x80
BIT_PASSAGEIRO = 0x40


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
    return dados.decode(errors="ignore")


def enviar(ser, cmd, espera=1.5):
    """Envia um comando ao ELM327 e devolve a resposta como texto."""
    ser.reset_input_buffer()
    ser.write((cmd + "\r").encode())
    resp = ler_ate_prompt(ser, espera)
    resp = resp.replace("\r", " ").replace("\n", " ").strip()
    print(f"  > {cmd:<10} | {resp or '(sem resposta)'}")
    return resp


def _compacto(texto):
    return "".join(texto.split()).upper()


def extrair_byte(resp, marca="61A7"):
    """Extrai o byte de dados que vem logo apos '61 A7' na resposta."""
    s = _compacto(resp)
    i = s.find(marca)
    if i < 0:
        return None
    trecho = s[i + len(marca):i + len(marca) + 2]
    if len(trecho) == 2 and all(c in "0123456789ABCDEF" for c in trecho):
        return int(trecho, 16)
    return None


def inicializar(ser):
    print("--- Inicializando ELM327 ---")
    atz = enviar(ser, "ATZ", espera=3.0)
    if "ELM" not in atz.upper():
        print("Aviso: resposta inesperada do ELM327. Verifique o pareamento.")
    enviar(ser, "ATE0")   # desativa eco
    enviar(ser, "ATL0")   # desativa quebras de linha extras
    enviar(ser, "ATSP6")  # ISO 15765-4 CAN (11 bits, 500 kbps)
    sh = enviar(ser, "ATSH 7C0")
    if "OK" not in sh.upper():
        print("Erro: o adaptador nao aceitou 'ATSH 7C0' (clone limitado?).")
        return False
    return True


def ler_config(ser):
    resp = enviar(ser, "21 A7", espera=2.0)
    return extrair_byte(resp), resp


def mostrar_status(ser):
    atual, resp = ler_config(ser)
    if atual is None:
        print("\nNao foi possivel ler '21 A7'.")
        if resp:
            print(f"Resposta recebida: {resp}")
        return None, resp
    print(f"\n[BACKUP] Byte atual: 0x{atual:02X} ({atual:08b})")
    print(f"  Motorista : {'ATIVADO' if atual & BIT_MOTORISTA else 'desativado'}")
    print(f"  Passageiro: {'ATIVADO' if atual & BIT_PASSAGEIRO else 'desativado'}")
    return atual, resp


def fazer_backup(ser):
    """Le a configuracao e grava um arquivo .txt com data/hora no nome."""
    atual, resp = mostrar_status(ser)
    if atual is None:
        print("\nBackup nao gravado (a leitura falhou).")
        return
    agora = datetime.now()
    nome = f"backup_cinto_{agora:%Y-%m-%d_%H-%M-%S}.txt"
    motorista = "ATIVADO" if atual & BIT_MOTORISTA else "desativado"
    passageiro = "ATIVADO" if atual & BIT_PASSAGEIRO else "desativado"
    linhas = [
        "Backup - Bipe do cinto - Toyota Corolla 2018",
        f"Data/hora: {agora:%Y-%m-%d %H:%M:%S}",
        "",
        f"Byte de configuracao: 0x{atual:02X} ({atual:08b})",
        f"  Motorista : {motorista}",
        f"  Passageiro: {passageiro}",
        "",
        f"Resposta bruta do ELM327 (21 A7): {resp}",
    ]
    with open(nome, "w", encoding="utf-8") as arquivo:
        arquivo.write("\n".join(linhas) + "\n")
    print(f"\nBackup salvo em: {nome}")


def alterar(ser, bit, nome, ligar):
    """Habilita (ligar=True) ou desabilita (ligar=False) o ring de um lado."""
    atual, _ = mostrar_status(ser)
    if atual is None:
        return
    if bool(atual & bit) == ligar:
        estado = "habilitado" if ligar else "desabilitado"
        print(f"\nO ring do {nome} ja esta {estado} (nada a fazer).")
        return
    novo = (atual | bit) if ligar else (atual & ~bit)
    acao = "Habilitar" if ligar else "Desabilitar"
    print(f"Novo byte: 0x{novo:02X} ({novo:08b})")
    if input(f"{acao} o ring do {nome}? (s/N): ").strip().lower() != "s":
        print("Operacao cancelada.")
        return
    res = enviar(ser, f"3B A7 {novo:02X}", espera=2.0)
    if "7BA7" in _compacto(res):
        print("Gravacao confirmada (7B A7).")
        mostrar_status(ser)
    else:
        print("Atencao: resposta diferente de '7B A7'. Confira a saida acima.")


def menu():
    print("\n===== Bipe do cinto - Corolla 2018 =====")
    print("1 - Backup (ler e salvar em .txt)")
    print("2 - Desabilitar ring do MOTORISTA")
    print("3 - Desabilitar ring do PASSAGEIRO")
    print("4 - Habilitar ring do MOTORISTA")
    print("5 - Habilitar ring do PASSAGEIRO")
    print("0 - Sair")
    return input("Opcao: ").strip()


def main():
    print("Lembrete: ignicao em ON (painel aceso) e motor desligado.")
    ser = None
    try:
        # A porta rfcomm pode falhar na primeira conexao Bluetooth (EIO).
        # Tenta reabrir algumas vezes antes de desistir.
        for tentativa in range(1, 4):
            try:
                ser = serial.Serial(PORTA, BAUD, timeout=2)
                if inicializar(ser):
                    break
                ser.close()
                return 1
            except (serial.SerialException, OSError) as e:
                if ser is not None:
                    ser.close()
                    ser = None
                print(f"Falha na tentativa {tentativa}/3: {e}")
                if tentativa < 3:
                    print("Reabrindo a conexao Bluetooth...")
                    time.sleep(2)
        if ser is None:
            return 1
        while True:
            op = menu()
            if op == "1":
                fazer_backup(ser)
            elif op == "2":
                alterar(ser, BIT_MOTORISTA, "motorista", ligar=False)
            elif op == "3":
                alterar(ser, BIT_PASSAGEIRO, "passageiro", ligar=False)
            elif op == "4":
                alterar(ser, BIT_MOTORISTA, "motorista", ligar=True)
            elif op == "5":
                alterar(ser, BIT_PASSAGEIRO, "passageiro", ligar=True)
            elif op == "0":
                print("Saindo. Lembre-se de liberar a porta: sudo rfcomm release 0")
                break
            else:
                print("Opcao invalida.")
    except (serial.SerialException, OSError) as e:
        print(f"Erro de comunicacao em {PORTA}: {e}")
        print("A conexao Bluetooth caiu. Rode o script novamente (a porta rfcomm reconecta sozinha).")
        return 1
    finally:
        if ser is not None:
            ser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
