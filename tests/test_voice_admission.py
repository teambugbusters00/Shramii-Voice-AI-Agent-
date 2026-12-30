import threading
import time
from voice_service.admission import VoiceAdmission

def test_single_inference_one_waiter_and_reject_extra():
    gate=VoiceAdmission()
    assert gate.acquire()
    result=[]
    def waiter():
        result.append(gate.acquire(timeout=2))
        if result[-1]: gate.release()
    thread=threading.Thread(target=waiter)
    thread.start()
    deadline=time.monotonic()+1
    while not gate.status()["queued"] and time.monotonic()<deadline:
        time.sleep(.005)
    assert gate.status()=={"active":1,"queued":1,"capacity":1,"max_queue":1}
    assert not gate.acquire(timeout=.1)
    gate.release()
    thread.join(3)
    assert result==[True]
    assert gate.status()["active"]==0 and gate.status()["queued"]==0

def test_wait_timeout_releases_queue_slot():
    gate=VoiceAdmission()
    assert gate.acquire()
    assert not gate.acquire(timeout=.01)
    assert gate.status()["queued"]==0
    gate.release()
    assert gate.acquire()
    gate.release()
