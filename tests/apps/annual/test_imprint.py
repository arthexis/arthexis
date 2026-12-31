import pytest
from django.template.loader import render_to_string


@pytest.mark.django_db
def test_one_public_imprint_outside_back_issues(client, settings):
    settings.PUBLIC_WEB = True
    settings.ANNUAL_COVER_PRICE = "<sample>"
    html = client.get("/1967/01/01?drift=secret-value&campaign=private-value").content.decode()
    footer = html.split("<footer>")[1].split("</footer>")[0]
    assert html.count('id="qr-link"') == footer.count('id="qr-link"') == 1
    assert footer.index('id="imprint"') < footer.index('id="atlas-link"')
    assert 'viewBox="-4 -4 37 37"' in footer
    assert "Drift 0" in footer and "&lt;sample&gt;" in footer and "Precio recreado" in footer
    assert "secret-value" not in html and "private-value" not in html
    assert "Fuentes y mapas" in footer and "Tipografía de la edición" in footer
    assert '<section id="back"></section>' in html


def test_private_template_has_no_qr():
    html = render_to_string("base/annual/index.html", {"desk": True, "edition": {}})
    assert 'id="imprint"' not in html
    assert "function editionMatrix" not in html and "printEdition(key,target)" not in html
