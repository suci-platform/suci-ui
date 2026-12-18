# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
def test_health(c):
    assert c.get("/health").json() == {"status": "ok", "product": "Sūci UI"}


def test_the_sutra_is_served(c):
    r = c.get("/suci/sutras/reading-room.sutra.yaml")
    assert r.status_code == 200 and "sutra: reading-room" in r.text


def test_the_page_paints_with_rachana(c):
    r = c.get("/suci/page/reading-room")
    assert r.status_code == 200 and "rachana-view" in r.text


def test_the_data_protocol_serves_the_table(c):
    r = c.get("/suci/data/tables/shelves/rows")
    assert r.status_code == 200 and "Model Risk" in r.text
