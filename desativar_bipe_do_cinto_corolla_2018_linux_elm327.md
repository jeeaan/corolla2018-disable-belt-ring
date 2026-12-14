# Como Desativar o Bipe do Cinto de Segurança — Toyota Corolla 2018 (Linux + ELM327 Bluetooth)

Este guia descreve como desativar o alerta sonoro (*chime*) do cinto de segurança no **Toyota Corolla 2018** utilizando um notebook com **Linux**, um adaptador **OBD2 ELM327 Bluetooth** e um script **Python**, sem necessidade de aplicativos pagos.

> **Aviso Importante:** Este procedimento desativa apenas o **aviso sonoro** (a luz no painel continuará funcionando normalmente). O uso do cinto de segurança é obrigatório por lei e indispensável para o funcionamento adequado dos airbags.

---

## Pré-requisitos

* Notebook com Linux (`bluetoothctl`, `rfcomm` e `python3` instalados).
* Adaptador OBD2 ELM327 Bluetooth compatível com comandos avançados de cabeçalho CAN (`ATSH`). *(Nota: clones genéricos muito baratos etiquetados como "v2.1" costumam bloquear comandos `ATSH` e podem não funcionar).*
* Biblioteca `pyserial` instalada no Python:

```bash
pip install pyserial
# Ou via gerenciador de pacotes (Debian/Ubuntu/Mint):
sudo apt update && sudo apt install python3-serial
```

---

## Passo 1: Conectar o Adaptador e Criar a Porta Serial (`/dev/rfcomm0`)

1. Plugue o adaptador ELM327 na porta OBD2 do Corolla (localizada abaixo do painel, próximo à coluna de direção).
2. Gire a chave do veículo para a posição **ON** (painel aceso, motor desligado) — ou pressione o botão *Start/Stop* duas vezes sem pisar no freio.
3. No terminal do Linux, pareie o adaptador via `bluetoothctl` (o PIN padrão costuma ser `1234` ou `0000`):

```bash
bluetoothctl
scan on
# Aguarde aparecer o dispositivo (ex: OBDII - AA:BB:CC:11:22:33)
pair AA:BB:CC:11:22:33
trust AA:BB:CC:11:22:33
scan off
exit
```

4. Vincule o endereço MAC do adaptador à porta serial virtual `/dev/rfcomm0`:

```bash
sudo rfcomm bind 0 AA:BB:CC:11:22:33 1
sudo chmod 666 /dev/rfcomm0
```

*(Substitua `AA:BB:CC:11:22:33` pelo endereço MAC real do seu adaptador).*

---

## Passo 2: Script Python com Menu (Backup / Habilitar / Desabilitar)

Crie um arquivo chamado `corolla_cinto_menu.py` com o conteúdo abaixo:

```python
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


def enviar(ser, cmd, espera=0.4):
    """Envia um comando ao ELM327 e devolve a resposta como texto."""
    ser.reset_input_buffer()
    ser.write((cmd + "\r").encode())
    time.sleep(espera)
    resp = ser.read_all().decode(errors="ignore")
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
    atz = enviar(ser, "ATZ", espera=1.0)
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
    resp = enviar(ser, "21 A7", espera=0.6)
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
    res = enviar(ser, f"3B A7 {novo:02X}", espera=0.6)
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
    try:
        with serial.Serial(PORTA, BAUD, timeout=2) as ser:
            if not inicializar(ser):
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
    except serial.SerialException as e:
        print(f"Erro ao acessar {PORTA}: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

Execute o script no terminal:

```bash
python3 corolla_cinto_menu.py
```

*Para ajustar a porta ou a velocidade sem editar o código, use as variáveis `OBD_PORT` / `OBD_BAUD` (ex.: `OBD_PORT=/dev/rfcomm1 python3 corolla_cinto_menu.py`).*

A opção **1** grava um arquivo `backup_cinto_AAAA-MM-DD_HH-MM-SS.txt` no diretório atual, contendo data/hora, o byte lido e o estado de cada lado.

### Referência dos Valores Hexadecimais (`21 A7` / `3B A7`)

| Valor Hex | Comportamento do Alerta Sonoro |
| :--- | :--- |
| `C0` | Motorista e Passageiro **ativados** (padrão de fábrica) |
| `80` | Apenas **Motorista** ativado |
| `40` | Apenas **Passageiro** ativado |
| `00` | Motorista e Passageiro **desativados** |

*Para voltar ao padrão original, use as opções **4** (motorista) e **5**
(passageiro) do menu, ou grave o byte lido na opção **1** — ex.: `3B A7 C0`.*

---

## Passo 3: Finalização e Limpeza

1. Após receber a confirmação `7B A7`, desligue a ignição do veículo.
2. Remova o adaptador OBD2 da porta do carro.
3. No Linux, libere a porta serial virtual:

```bash
sudo rfcomm release 0
```

4. Ligue o carro e teste o funcionamento.
