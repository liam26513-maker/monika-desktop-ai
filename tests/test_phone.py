import json
import time
import urllib.error
import urllib.request

import pytest
from PIL import Image

from monika.phone import Phone
from monika.textproc import clean_for_speech, parse_reply, strip_stray_backslashes


@pytest.fixture
def phone(tmp_path):
    sp = tmp_path / "sprites"
    sp.mkdir()
    Image.new("RGBA", (4, 4)).save(sp / "SMILE.png")
    ph = Phone(tmp_path, lambda t: {"tag": "SMILE", "text": "eco: " + t, "audio": None}, sprites=sp, cfg={"port": 0})
    ph.start()
    yield ph
    ph.stop()


def get(ph, path, token=None):
    sep = "&" if "?" in path else "?"
    return urllib.request.urlopen(f"http://127.0.0.1:{ph.port}{path}{sep}t={token or ph.token}", timeout=5)


def test_wrong_or_missing_token_is_refused(phone):
    with pytest.raises(urllib.error.HTTPError) as e:
        get(phone, "/state", token="nope")
    assert e.value.code == 403


def test_chat_roundtrip_and_connection_tracking(phone):
    assert not phone.connected()
    assert json.load(get(phone, "/state?since=0")) == {"here": False, "msgs": []} and phone.connected()
    urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{phone.port}/say?t={phone.token}",
                                                  data=json.dumps({"text": "ciao"}).encode(), method="POST"), timeout=5)
    for _ in range(50):
        msgs = json.load(get(phone, "/state?since=0"))["msgs"]
        if msgs:
            break
        time.sleep(0.1)
    assert msgs[0]["text"] == "eco: ciao" and not json.load(get(phone, f"/state?since={msgs[0]['id']}"))["msgs"]
    assert get(phone, "/sprite/SMILE_talk.png").read()[:4] == b"\x89PNG"      # falls back to the calm frame


def test_phone_tag_and_stray_backslashes():
    assert parse_reply("[SMILE] Vengo da te.\n[[PHONE: on]]").phone is True
    assert parse_reply("[SMILE] Torno.\n[[PHONE: off]]").phone is False and "PHONE" not in clean_for_speech("a [[PHONE: on]]")
    bs = chr(92)
    assert strip_stray_backslashes(f"ciao {bs}\nmondo ```ls {bs}\n -la```") == f"ciao\nmondo ```ls {bs}\n -la```"
