"""Keep the legacy TI ActiveX object in one COM apartment.
Tk and background SBS readers may submit calls from different threads.
A hung vendor call cannot be killed safely: quarantine the session and never retry.
"""
import queue
import threading


class TIWorker:
    _session_lock = threading.Lock()

    def __init__(self, factory=None, timeout=3.0):
        self.timeout = timeout
        self.requests = queue.Queue()
        self.ready = queue.Queue(maxsize=1)
        self.lock = threading.Lock()
        self.closed = False
        self.worker = threading.Thread(target=self._run, args=(factory,), daemon=True)
        if not self._session_lock.acquire(blocking=False):
            raise RuntimeError("Previous TI session is still closing; wait or restart the application")
        try:
            self.worker.start()
        except Exception:
            self._session_lock.release()
            raise
        try:
            self.board = self._result(self.ready, max(timeout, 5.0))
        except Exception:
            self.close()
            raise

    @staticmethod
    def _factory():
        import win32com.client
        return win32com.client.Dispatch("BQ80XRW.Bq80xRWCtrl.1")

    def _run(self, factory):
        ti = None
        opened = False
        com = None
        try:
            if factory is None:
                import pythoncom
                pythoncom.CoInitialize()
                com = pythoncom
            ti = (factory or self._factory)()
            count, name = ti.GetFreeBoards(2, 0, "")
            if count != 1:
                raise RuntimeError("Need exactly one free TI adapter (found %d). Close bqStudio." % count)
            board = (name or "").strip("\x00\r\n;, |")
            if not board or ti.OpenDevice(board) != 0:
                raise RuntimeError("TI OpenDevice failed")
            opened = True
            self.ready.put((True, board))
            while True:
                job = self.requests.get()
                if job is None or self.closed:
                    break
                method, args, reply = job
                try:
                    reply.put((True, getattr(ti, method)(*args)))
                except Exception as exc:
                    reply.put((False, RuntimeError(str(exc))))
        except Exception as exc:
            self.ready.put((False, RuntimeError("TI BQ80xRW unavailable or failed: %s. Check 32-bit TI runtime and close bqStudio." % exc)))
        finally:
            if opened:
                try:
                    ti.CloseDevice()
                except Exception:
                    pass
            ti = None
            try:
                if com is not None:
                    com.CoUninitialize()
            finally:
                self._session_lock.release()

    @staticmethod
    def _result(reply, timeout):
        try:
            ok, value = reply.get(timeout=timeout)
        except queue.Empty:
            raise TimeoutError("TI control timed out; disconnect and reconnect after driver returns")
        if not ok:
            raise value
        return value

    def _call(self, method, *args):
        with self.lock:
            if self.closed:
                raise RuntimeError("TI session closed; reconnect adapter")
            reply = queue.Queue(maxsize=1)
            self.requests.put((method, args, reply))
            try:
                return self._result(reply, self.timeout)
            except TimeoutError:
                self.close()
                raise

    def ReadSMBusWord(self, *args):
        return self._call("ReadSMBusWord", *args)

    def ReadSMBusBlock(self, *args):
        return self._call("ReadSMBusBlock", *args)

    def WriteSMBusWord(self, *args):
        return self._call("WriteSMBusWord", *args)

    def CloseDevice(self):
        self.close()

    def close(self):
        # Do not block the UI waiting for a stuck proprietary driver.
        self.closed = True
        self.requests.put(None)
