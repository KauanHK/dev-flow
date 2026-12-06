import os
import struct
import subprocess
import sys
import tempfile
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(RAIZ, "scripts", "gerar_icone.py")
ICONE = os.path.join(RAIZ, "plugins", "fluxo", ".claude-plugin", "icon.png")


def gerar(destino):
    subprocess.run(
        [sys.executable, SCRIPT, destino], check=True, capture_output=True, text=True
    )
    with open(destino, "rb") as f:
        return f.read()


class GerarIcone(unittest.TestCase):
    def test_gera_png_rgb_512_identico_ao_commitado(self):
        with tempfile.TemporaryDirectory() as tmp:
            gerado = gerar(os.path.join(tmp, "icon.png"))
        self.assertEqual(gerado[:8], b"\x89PNG\r\n\x1a\n")
        tamanho, tipo = struct.unpack(">I4s", gerado[8:16])
        self.assertEqual((tamanho, tipo), (13, b"IHDR"))
        largura, altura, profundidade, cor, comp, filtro, entrelaca = struct.unpack(
            ">IIBBBBB", gerado[16:29]
        )
        self.assertEqual((largura, altura), (512, 512))
        self.assertEqual((profundidade, cor), (8, 2))  # 8 bits por canal, RGB
        self.assertEqual((comp, filtro, entrelaca), (0, 0, 0))
        with open(ICONE, "rb") as f:
            self.assertEqual(gerado, f.read(), "icon.png commitado está desatualizado")

    def test_e_deterministico(self):
        with tempfile.TemporaryDirectory() as tmp:
            primeiro = gerar(os.path.join(tmp, "a.png"))
            segundo = gerar(os.path.join(tmp, "b.png"))
        self.assertEqual(primeiro, segundo)


if __name__ == "__main__":
    unittest.main()
