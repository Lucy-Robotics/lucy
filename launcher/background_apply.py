import threading


class BackgroundApply:
    def __init__(self, apply):
        self._apply = apply
        self._lock = threading.Lock()
        self._running = False
        self._again = False
        self._thread = None
        self.error = None

    @property
    def busy(self):
        with self._lock:
            return self._running

    def request(self, state):
        with self._lock:
            if self._running:
                self._again = True
                return
            self._running = True
            self._thread = threading.Thread(
                target=self._run, args=(state,), daemon=True
            )
            self._thread.start()

    def wait(self):
        if self._thread is not None:
            self._thread.join()

    def _run(self, state):
        while True:
            try:
                self._apply(state)
                self.error = None
            except Exception as exc:
                self.error = str(exc) or type(exc).__name__
            with self._lock:
                if not self._again:
                    self._running = False
                    return
                self._again = False
