"""voice.phone_voice (v0.1.224): omissão = a predefinida do core; à parte da voz do site; exposição decidida."""
from genesis_profile_schema.client_profile_schema import ClientProfileSchema, ProfileVoice
from genesis_profile_schema.exposure import CLIENT_READ, exposure_of


def test_empty_by_default_and_apart_from_the_site_voice():
    v = ProfileVoice.model_validate({"voice": "marin"})
    assert v.phone_voice == "" and v.voice == "marin"


def test_an_unknown_name_never_blocks_the_profile():
    """O core decide pela forma e cai na predefinida; um perfil não deixa de gravar por causa da voz."""
    assert ProfileVoice.model_validate({"phone_voice": "xx"}).phone_voice == "xx"


def test_exposure_and_place():
    assert exposure_of("voice.phone_voice") == CLIENT_READ
    assert "phone_voice" in ClientProfileSchema.model_json_schema()["$defs"]["ProfileVoice"]["properties"]
