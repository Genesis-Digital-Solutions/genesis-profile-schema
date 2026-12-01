"""language.curated_translations (v0.1.192): omissão = o de sempre; só dois valores; exposição decidida."""
import pytest
from pydantic import ValidationError

from genesis_profile_schema.client_profile_schema import ClientProfileSchema, ProfileLanguage
from genesis_profile_schema.exposure import CLIENT_READ, exposure_of


def test_default_is_serve_draft_so_the_fleet_does_not_change():
    assert ProfileLanguage().curated_translations == "serve_draft"
    assert ProfileLanguage.model_validate({}).curated_translations == "serve_draft"


def test_require_approval_is_accepted():
    lang = ProfileLanguage.model_validate({"curated_translations": "require_approval"})
    assert lang.curated_translations == "require_approval"


@pytest.mark.parametrize("bad", ["approve", "", None, True, "REQUIRE_APPROVAL", "draft"])
def test_anything_else_is_refused(bad):
    with pytest.raises(ValidationError):
        ProfileLanguage.model_validate({"curated_translations": bad})


def test_exposure_is_client_read():
    assert exposure_of("language.curated_translations") == CLIENT_READ


def test_the_field_lives_in_the_profile_language_block():
    assert "curated_translations" in ClientProfileSchema.model_json_schema()["$defs"]["ProfileLanguage"]["properties"]
