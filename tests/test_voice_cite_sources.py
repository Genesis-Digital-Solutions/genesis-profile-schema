"""voice.cite_sources (Dez 2026): omissão = o de sempre; só booleano verdadeiro; exposição decidida."""
import pytest
from pydantic import ValidationError

from genesis_profile_schema.client_profile_schema import ClientProfileSchema, ProfileVoice
from genesis_profile_schema.exposure import CLIENT_READ, exposure_of


def test_default_is_off_so_the_fleet_does_not_change():
    assert ProfileVoice().cite_sources is False
    assert ProfileVoice.model_validate({}).cite_sources is False


def test_true_is_accepted():
    assert ProfileVoice.model_validate({"cite_sources": True}).cite_sources is True


@pytest.mark.parametrize("bad", ["true", "yes", 1, None, "on"])
def test_only_a_real_boolean_is_accepted(bad):
    with pytest.raises(ValidationError):
        ProfileVoice.model_validate({"cite_sources": bad})


def test_exposure_is_client_read():
    assert exposure_of("voice.cite_sources") == CLIENT_READ


def test_the_field_lives_in_the_voice_block():
    assert "cite_sources" in ClientProfileSchema.model_json_schema()["$defs"]["ProfileVoice"]["properties"]
