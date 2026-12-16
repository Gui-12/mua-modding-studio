"""Conferências do registro de erros (crashlog.py). Só biblioteca padrão."""
import contextlib
import datetime
import io
import os
import sys
import tempfile
import threading
import tkinter
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import crashlog  # noqa: E402


def _exc():
    try:
        1 / 0
    except ZeroDivisionError:
        return sys.exc_info()


class RedactTests(unittest.TestCase):
    def test_redact_replaces_profile_both_slashes_and_case(self):
        with mock.patch("os.path.expanduser", return_value=r"C:\Users\fulano"):
            out = crashlog.redact("C:\\Users\\fulano\\x e c:/users/FULANO/y")
        self.assertNotIn("fulano", out.lower())
        self.assertEqual(out.count("%USERPROFILE%"), 2)


class ReportTests(unittest.TestCase):
    def test_report_has_version_python_os_context_traceback(self):
        t, e, tb = _exc()
        rep = crashlog.build_report(t, e, tb, context="Janela X")
        self.assertIn(crashlog.APP_VERSION, rep)
        self.assertIn(sys.version.split()[0], rep)
        self.assertIn("Janela X", rep)
        self.assertIn("ZeroDivisionError", rep.strip().splitlines()[-1])


class LogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_write_log_creates_file_and_rotates(self):
        today = datetime.date.today()
        for i in range(20):
            d = today - datetime.timedelta(days=20 + i)
            open(os.path.join(self.tmp.name, d.isoformat() + ".log"), "w").close()
        path = crashlog.write_log("relatorio", self.tmp.name)
        self.assertTrue(path and os.path.isfile(path))
        left = [f for f in os.listdir(self.tmp.name) if f.endswith(".log")]
        self.assertEqual(left, [os.path.basename(path)])

    def test_write_log_big_file_is_moved_aside(self):
        name = datetime.date.today().isoformat() + ".log"
        with open(os.path.join(self.tmp.name, name), "wb") as f:
            f.write(b"x" * (1024 * 1024 + 10))
        path = crashlog.write_log("novo", self.tmp.name)
        self.assertTrue(os.path.isfile(os.path.join(self.tmp.name, name[:-4] + ".1.log")))
        self.assertLess(os.path.getsize(path), 1024 * 1024)

    def test_write_log_never_raises_on_unwritable_dir(self):
        plain = os.path.join(self.tmp.name, "arquivo")
        open(plain, "w").close()
        self.assertIsNone(crashlog.write_log("x", os.path.join(plain, "sub")))


class LogExceptionTests(unittest.TestCase):
    def test_log_exception_writes_context_and_message(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(crashlog, "LOG_DIR", tmp):
            try:
                raise ValueError("deu ruim ao gravar")
            except ValueError as e:
                path = crashlog.log_exception("Trocar skin", e)
            self.assertTrue(path and os.path.isfile(path))
            text = open(path, encoding="utf-8").read()
            self.assertIn("Trocar skin", text)
            self.assertIn("deu ruim ao gravar", text)

    def test_log_exception_never_raises(self):
        with mock.patch.object(crashlog, "LOG_DIR", os.path.join(tempfile.gettempdir(), "x", "\0invalido")):
            self.assertIsNone(crashlog.log_exception("ctx", ValueError("x")))


class HandlerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.saved = (sys.excepthook, threading.excepthook, tkinter.Tk.report_callback_exception,
                      crashlog.LOG_DIR)
        self.addCleanup(self._restore)
        crashlog.LOG_DIR = self.tmp.name
        crashlog._reset_for_tests()

    def _restore(self):
        sys.excepthook, threading.excepthook, tkinter.Tk.report_callback_exception, crashlog.LOG_DIR = self.saved

    def test_handler_survives_show_raising(self):
        def boom(report, path):
            raise RuntimeError("diálogo quebrou")
        crashlog.install("teste", show=boom)
        with contextlib.redirect_stderr(io.StringIO()):
            crashlog.handle(*_exc())  # não pode propagar
        self.assertTrue(os.listdir(self.tmp.name))

    def test_same_error_throttled(self):
        calls = []
        crashlog.install("teste", show=lambda r, p: calls.append(p))
        def raise_here():
            try:
                1 / 0
            except ZeroDivisionError:
                return sys.exc_info()
        crashlog.handle(*raise_here())
        crashlog.handle(*raise_here())
        self.assertEqual(len(calls), 1)

    def test_install_hooks(self):
        crashlog.install("teste", show=lambda r, p: None)
        self.assertIs(sys.excepthook, crashlog.handle)
        self.assertIs(threading.excepthook, crashlog._thread_hook)
        self.assertIs(tkinter.Tk.report_callback_exception, crashlog._tk_hook)

    def test_reentrancy_guard(self):
        seen = []
        def show(report, path):
            seen.append(1)
            crashlog.handle(*_exc())  # erro dentro do diálogo: não pode recursar
        crashlog.install("teste", show=show)
        crashlog.handle(*_exc())
        self.assertEqual(len(seen), 1)


if __name__ == "__main__":
    unittest.main()
