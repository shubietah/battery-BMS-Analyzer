"""Shared battery read rule: keep trying until the pack gives a usable reading, then return it once.

The caller beeps once, stops and shows the data. Used by Makita LXT (ArduinoOBI) and Dyson V11/V15
(data-line listener). The SBS Find battery search follows the same rule in bms_app.py."""
import time


class Retry(Exception):
    """No usable reading yet (pack not seated, not awake or a damaged reply). Try again."""


class Cancelled(Exception):
    """The user pressed Stop before a reading arrived."""


def until_found(attempt, cancelled, on_wait=None, interval=1.0, sleep=time.sleep):
    """Call attempt() until it returns a value. attempt raises Retry for 'not yet'; any other error stops.
    Returns (value, attempts). on_wait(attempts, reason) reports each miss."""
    tries = 0
    while True:
        if cancelled():
            raise Cancelled("Stopped before a reading")
        tries += 1
        try:
            return attempt(), tries
        except Retry as why:
            if on_wait:
                on_wait(tries, str(why))
        waited = 0.0
        while waited < interval:
            if cancelled():
                raise Cancelled("Stopped before a reading")
            step = min(0.1, interval - waited)
            sleep(step)
            waited += step
