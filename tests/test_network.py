import json

from monika import network


def report(now, **dns):
    return {"link": {"dns": ["10.0.0.1"], "index": 1}, "wifi": None, "ping": 20, "used": 0, "hogs": [], "speed": None,
            "dns_now": now, "dns": {"Cloudflare": None, "Google": None, "Quad9": None, **dns}}


def test_intent():
    assert network.wanted("velocizza internet") == network.wanted("fai una scansione della rete") == "scan"
    assert network.wanted("il wifi è lento") == "scan" and network.wanted("ripristina la rete") == "restore"
    assert network.wanted("il pc va lento") is None and network.wanted("parlami della rete neurale") is None


def test_dns_change_only_when_clearly_faster():
    assert network.best(report(50, Google=15)) == ("Google", 15)
    assert network.best(report(20, Google=17)) is None
    assert network.best(report(None, Quad9=40)) == ("Quad9", 40)


def test_dns_is_backed_up_once_and_restored(tmp_path, monkeypatch):
    state = {"static": "", "dns": ["10.0.0.1"]}
    ran = []

    def elevated(cmd):
        ran.append(cmd)
        reset = "-Reset" in cmd
        state.update(static="" if reset else cmd.split()[-1], dns=["10.0.0.1"] if reset else cmd.split()[-1].split(","))

    monkeypatch.setattr(network, "_elevated", elevated)
    monkeypatch.setattr(network, "link", lambda: dict(state))
    backup = tmp_path / "dns.json"
    assert network.set_dns(7, network.DNS["Google"], backup) and network.set_dns(7, network.DNS["Quad9"], backup)
    assert json.loads(backup.read_text()) == {"index": 7, "static": ""}
    assert network.restore(backup) and ran[-1].endswith("-ResetServerAddresses") and not backup.exists()
