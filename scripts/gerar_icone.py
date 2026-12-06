#!/usr/bin/env python3
"""Gera o ícone do plugin: um PNG RGB de 512 x 512 px, só com a biblioteca padrão.

Três blocos ligados por setas (um fluxo), em duas cores. O resultado é
determinístico: os mesmos bytes em qualquer máquina e versão do Python. Por isso o
PNG usa blocos "stored" do deflate, escritos aqui, e não o `zlib.compress`, cuja
saída muda entre implementações do zlib.

Uso: python3 scripts/gerar_icone.py [saida.png]
Sem argumento, grava em plugins/fluxo/.claude-plugin/icon.png.
"""

import struct
import sys
import zlib
from pathlib import Path

LADO = 512
FUNDO = (30, 58, 138)
FRENTE = (245, 245, 245)
PADRAO = (
    Path(__file__).resolve().parent.parent
    / "plugins"
    / "fluxo"
    / ".claude-plugin"
    / "icon.png"
)

BLOCOS = [(48, 208, 96), (208, 208, 96), (368, 208, 96)]  # x, y, lado
SETAS = [(144, 248), (304, 248)]  # x onde a haste começa, y do topo da haste


def frente(x, y):
    for bx, by, lado in BLOCOS:
        if bx <= x < bx + lado and by <= y < by + lado:
            return True
    for sx, sy in SETAS:
        if sx + 8 <= x < sx + 36 and sy <= y < sy + 16:  # haste
            return True
        if sx + 36 <= x < sx + 56:  # ponta, um triângulo apontando para a direita
            meio = sy + 8
            if abs(y - meio) < (sx + 56 - x) * 22 // 20:
                return True
    return False


def linhas():
    dados = bytearray()
    for y in range(LADO):
        dados.append(0)  # filtro "nenhum"
        for x in range(LADO):
            dados.extend(FRENTE if frente(x, y) else FUNDO)
    return bytes(dados)


def zlib_stored(dados):
    saida = bytearray(b"\x78\x01")
    for i in range(0, len(dados), 65535):
        bloco = dados[i : i + 65535]
        final = 1 if i + 65535 >= len(dados) else 0
        saida += struct.pack("<BHH", final, len(bloco), len(bloco) ^ 0xFFFF) + bloco
    saida += struct.pack(">I", zlib.adler32(dados))
    return bytes(saida)


def pedaco(tipo, dados):
    corpo = tipo + dados
    return struct.pack(">I", len(dados)) + corpo + struct.pack(">I", zlib.crc32(corpo))


def png():
    ihdr = struct.pack(">IIBBBBB", LADO, LADO, 8, 2, 0, 0, 0)  # 8 bits, RGB
    return (
        b"\x89PNG\r\n\x1a\n"
        + pedaco(b"IHDR", ihdr)
        + pedaco(b"IDAT", zlib_stored(linhas()))
        + pedaco(b"IEND", b"")
    )


def main(argv):
    if len(argv) > 2 or (len(argv) == 2 and argv[1] in ("-h", "--help")):
        print(__doc__)
        return 0 if len(argv) == 2 else 2
    destino = Path(argv[1]) if len(argv) == 2 else PADRAO
    destino.write_bytes(png())
    print(f"{destino}: {destino.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
