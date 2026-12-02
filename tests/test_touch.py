from monika.touch import Touch

W, H = 400.0, 520.0


def stroke(t, start, n=40, step=18.0, y=100.0, dt=0.05):
    """Back-and-forth movement across the head; returns (reactions, time)."""
    out, x, d, now = [], 160.0, 1, start
    for _ in range(n):
        x += d * step
        if x > 300 or x < 120:
            d = -d
        now += dt
        r = t.move(x, y, W, H, now)
        if r:
            out.append(r)
    return out, now


def test_zones():
    t = Touch()
    assert t.zone(200, 100, W, H) == "head" and t.zone(200, 400, W, H) == "body" and t.zone(-5, 10, W, H) is None


def test_stroking_the_head_escalates_and_ends_with_a_thank_you():
    t = Touch()
    rs, now = stroke(t, 0.0, n=200, dt=0.06)
    tags = [r.tag for r in rs]
    assert tags[0] == "SHY" and "CONTENT" in tags and tags == sorted(tags, key=["SHY", "CONTENT", "LAUGH"].index)
    assert sum(1 for r in rs if r.event) == 1                      # the LLM hears about it once per stroke
    end = t.tick(now + 1.2)
    assert end.tag == "SMILE" and end.line and "smesso" in end.event and t.tick(now + 5) is None


def test_a_straight_swipe_or_the_body_is_not_a_caress():
    t = Touch()
    assert [t.move(150 + i * 5, 100, W, H, i * 0.02) for i in range(40)] == [None] * 40   # one direction only: no reversals
    assert all(t.move(100 + i % 40, 400, W, H, i * 0.05) is None for i in range(100))      # body
    assert Touch({"enabled": False}).move(200, 100, W, H, 0) is None


def test_pause_resets_the_stroke_and_lines_are_rate_limited():
    t = Touch()
    rs, now = stroke(t, 0.0, n=60)
    assert rs and t.stage >= 1
    t.tick(now + 2)
    rs2, _ = stroke(t, now + 3, n=60)
    assert rs2 and rs2[0].tag == "SHY" and rs2[0].line is None     # same minute: reaction yes, spoken line no (12 s gap)


def test_pokes_and_spam():
    t = Touch()
    a = t.click(200, 100, W, H, 0.0); b = t.click(200, 400, W, H, 1.0)
    assert a.tag == "SURPRISED" and b.tag == "SURPRISED" and a.line and b.line
    t.click(200, 100, W, H, 1.5)
    s = t.click(200, 100, W, H, 2.0)
    assert s.tag == "CONCERNED" and "punzecchiando" in s.event
    assert t.click(900, 900, W, H, 3.0) is None                    # outside the sprite
