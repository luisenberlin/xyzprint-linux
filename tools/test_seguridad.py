#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Nada debe arrancar la impresora sin una confirmación explícita.

Ejecutar: python3 tools/test_seguridad.py  (no necesita impresora ni Caja).
"""
import importlib.util
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Xyzsend(unittest.TestCase):
    def ejecutar(self, *args):
        with tempfile.TemporaryDirectory() as d:
            cli, registro = Path(d) / "cli", Path(d) / "llamadas"
            cli.write_text(f'#!/bin/sh\necho "$@" >> "{registro}"\n')
            cli.chmod(0o755)
            gcode = Path(d) / "p.gcode"
            gcode.write_text("G21 ;\n")
            r = subprocess.run([str(ROOT / "tools/xyzsend"), "--port", f"{d}/sin-puerto", *args, str(gcode)],
                               stdin=subprocess.DEVNULL, capture_output=True, text=True,
                               env={**os.environ, "XYZPRINT_CLI": str(cli)})
            return r, registro.read_text() if registro.exists() else ""

    def test_sin_terminal_y_sin_y_no_envia_nada(self):
        r, llamadas = self.ejecutar()
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("send", llamadas)

    def test_con_y_envia(self):
        r, llamadas = self.ejecutar("-y")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("send", llamadas)


class Caja(unittest.TestCase):
    """La extensión se carga con un `gi` de mentira."""

    def activar(self, confirmacion, terminal):
        gi = types.ModuleType("gi")
        gi.require_version = lambda *a: None
        repo = types.ModuleType("gi.repository")
        repo.GObject = types.SimpleNamespace(GObject=type("GObject", (), {}))
        repo.Caja = types.SimpleNamespace(MenuProvider=type("MenuProvider", (), {}))
        sys.modules.update({"gi": gi, "gi.repository": repo})
        sys.dont_write_bytecode = True
        spec = importlib.util.spec_from_file_location("caja_ext", ROOT / "packaging/caja/xyzprint-caja.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        ordenes = []
        m.subprocess = types.SimpleNamespace(Popen=lambda o, **k: ordenes.append(o),
                                             SubprocessError=subprocess.SubprocessError)
        m.ruta_local = lambda f: "/tmp/p.gcode"
        m.buscar_xyzsend = lambda: "/bin/xyzsend"
        m.buscar_terminal = lambda: terminal
        m.confirmar = lambda r: confirmacion
        m.XYZPrintMenu.on_activar(None, None, [None])
        return " | ".join(" ".join(o) for o in ordenes)

    def test_confirmado_no_vuelve_a_preguntar(self):
        self.assertIn("/bin/xyzsend --yes", self.activar(True, "/usr/bin/mate-terminal"))
        self.assertIn('"$1" --yes', self.activar(True, None))

    def test_sin_zenity_con_terminal_pregunta_xyzsend(self):
        orden = self.activar(None, "/usr/bin/mate-terminal")
        self.assertIn("/bin/xyzsend", orden)
        self.assertNotIn("--yes", orden)

    def test_sin_zenity_ni_terminal_no_imprime(self):
        orden = self.activar(None, None)
        self.assertNotIn("xyzsend --", orden)
        self.assertNotIn("--yes", orden)

    def test_cancelado_no_hace_nada(self):
        self.assertEqual(self.activar(False, "/usr/bin/mate-terminal"), "")


if __name__ == "__main__":
    unittest.main()
