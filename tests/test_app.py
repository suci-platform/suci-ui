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


def test_the_page_loads_elements_4_2_0_from_rachana_1_10(c):
    import re
    from drishti_rachana.assets import ELEMENTS_VERSION
    assert ELEMENTS_VERSION == "4.2.0"
    html = c.get("/suci/page/reading-room").text
    paths = re.findall(r"""(?:src|href)=["']([^"']*drishti-elements[^"']*)["']""", html)
    assert paths and all(f"drishti-elements/{ELEMENTS_VERSION}/" in p for p in paths), paths
    assert c.get(paths[0]).status_code == 200
