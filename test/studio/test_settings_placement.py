"""Every catalogue field has a place on the settings screen (same guard idea as the sources screen).

A field is placed when: its group is "" (shown with its section: general, advanced, privacy, performance,
publish, studio, ...), or "__active__" (the activation row of the LLM screen), or a provider of the SAME
section listed by the screen. A field with a provider group that the screen does not list would never be
shown: this test fails for it.
"""

from app.controllers.studio.settings import _provider_entries
from app.studio.settings.catalogue import CATALOGUE

def test_every_field_has_a_place_on_the_screen():
    providers = {(e.section, e.id) for e in _provider_entries()}
    problems = []
    for section in CATALOGUE:
        for f in section.fields:
            if f.group in ("", "__active__"):
                continue
            if (section.id, f.group) not in providers:
                problems.append(f"{f.path}: group {f.group!r} is not a provider of section {section.id!r}")
    assert not problems, problems


def test_general_section_shows_its_server_fields_except_language():
    general = next(s for s in CATALOGUE if s.id == "general")
    paths = {f.path for f in general.fields}
    assert {"ui.hide_log", "ui.tts_server", "ui.language"} <= paths
