import pytest

from apps.annual.ribbons import segments
from apps.configuration.codec import ConfigurationError


def test_spaces_escapes_and_no_original():
    spans = segments(r'[fecha] \[\[nota\]\] \| [[          |nueva\|voz]][[oculto|sí]]')
    assert spans[0]["text"] == "[fecha] [[nota]] | "
    assert spans[1]["text"] == "nueva|voz"
    assert spans[1]["em"] == 10 * segments("[[ |a]]")[0]["em"]
    assert spans[2]["text"] == "sí"
    assert "oculto" not in str(spans)
    assert segments("[[W|x]]", headline=True) != segments("[[i|x]]", headline=True)


@pytest.mark.parametrize("source", [
    "[[x]]", "]]", "[[a|b", "[[|b]]", "[[x|  ]]", "[[x|a|b]]", "[[x|[[b|c]]]]",
])
def test_invalid_interventions(source):
    with pytest.raises(ConfigurationError):
        segments(source)
