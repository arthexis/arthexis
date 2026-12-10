import pytest
from django.contrib.auth.models import Permission

from apps.sigils.models import SigilRoot
from apps.sigils.resolver import Binding, Scope, SigilError, preview, resolve, resolve_inputs

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(django_user_model):
    return django_user_model.objects.create_superuser(username="sigil-owner")


@pytest.fixture
def delegate(django_user_model):
    actor = django_user_model.objects.create_user(username="sigil-delegate")
    actor.user_permissions.add(Permission.objects.get(
        content_type__app_label="sigils", codename="view_sigilroot"
    ))
    return actor


@pytest.fixture
def context():
    SigilRoot.objects.create(prefix="REQUEST", context_type="request", user_safe=True)
    SigilRoot.objects.create(prefix="PRIVATE", context_type="private", user_safe=False)
    return Scope(
        roots={"REQUEST": "request", "PRIVATE": "private"},
        bindings={
            "[REQUEST.ID]": Binding("integer", "request:2", value=42, visible=False),
            "[REQUEST.ALIAS]": Binding("integer", "config:1", reference="[REQUEST.ID]"),
            "[REQUEST.SECRET]": Binding("string", "request:2", value="never-return", sensitive=True),
            "[PRIVATE.ID]": Binding("integer", "private:1", value=7),
        },
    )


def test_nested_resolution_and_deterministic_preview(owner, context):
    result = resolve("[REQUEST.ALIAS]", actor=owner, scope=context, expected_kind="integer")
    assert result.value == 42
    assert [p.source_revision for p in result.provenance] == ["config:1", "request:2"]
    first = preview("[REQUEST.ALIAS]", actor=owner, scope=context)
    assert first == preview("[REQUEST.ALIAS]", actor=owner, scope=context)
    assert first["ok"] is True


def test_visibility_is_not_authorization(owner, delegate, context):
    assert resolve("[REQUEST.ID]", actor=owner, scope=context).value == 42
    assert preview("[REQUEST.ID]", actor=delegate, scope=context) == {
        "ok": False, "error": "unavailable"
    }
    restricted = Scope(context.roots, context.bindings, frozenset({"[REQUEST.ALIAS]"}))
    assert preview("[REQUEST.ALIAS]", actor=delegate, scope=restricted)["ok"] is False
    allowed = Scope(context.roots, context.bindings, frozenset({
        "[REQUEST.ID]", "[REQUEST.ALIAS]", "[PRIVATE.ID]", "[REQUEST.SECRET]",
    }))
    assert resolve("[REQUEST.ALIAS]", actor=delegate, scope=allowed).value == 42
    assert preview("[PRIVATE.ID]", actor=delegate, scope=allowed)["ok"] is False
    assert preview("[REQUEST.SECRET]", actor=delegate, scope=allowed)["ok"] is False
    assert preview("[REQUEST.SECRET]", actor=owner, scope=context) == {
        "ok": False, "error": "unavailable"
    }


def test_cycle_missing_wrong_type_and_inactive_root(owner, context):
    cycle = Scope(context.roots, {
        "[REQUEST.A]": Binding("integer", "1", reference="[REQUEST.B]"),
        "[REQUEST.B]": Binding("integer", "1", reference="[REQUEST.A]"),
    })
    assert preview("[REQUEST.A]", actor=owner, scope=cycle)["error"] == "cycle"
    assert preview("[REQUEST.MISSING]", actor=owner, scope=context)["error"] == "unavailable"
    assert preview("[REQUEST.ID]", actor=owner, scope=context, expected_kind="string")["error"] == "invalid_type"
    SigilRoot.objects.filter(prefix="REQUEST").update(active=False)
    assert preview("[REQUEST.ID]", actor=owner, scope=context)["error"] == "unavailable"


def test_action_inputs_fail_closed(owner, context):
    types = {"id": "integer", "name": "string"}
    good = resolve_inputs(
        {"id": {"sigil": "[REQUEST.ID]"}, "name": {"literal": "test"}},
        parameter_types=types, actor=owner, scope=context,
    )
    assert good["id"].value == 42 and good["id"].provenance
    assert good["name"].value == "test" and not good["name"].provenance
    for arguments in (
        {"id": {"sigil": "[REQUEST.MISSING]"}, "name": {"literal": "test"}},
        {"id": {"literal": True}, "name": {"literal": "test"}},
        {"id": {"literal": 1}, "name": {"literal": "unresolved [REQUEST.ID]"}},
        {"id": {"literal": 1}},
        {"id": {"literal": 1}, "name": {"literal": "test", "sigil": "[REQUEST.ID]"}},
    ):
        with pytest.raises(SigilError):
            resolve_inputs(arguments, parameter_types=types, actor=owner, scope=context)


def test_action_input_does_not_expand_or_pass_unresolved_bound_text(owner, context):
    scope = Scope(context.roots, {
        "[REQUEST.TEXT]": Binding("string", "request:2", value="literal [REQUEST.ID]"),
    })
    with pytest.raises(SigilError) as exc:
        resolve_inputs(
            {"name": {"sigil": "[REQUEST.TEXT]"}},
            parameter_types={"name": "string"}, actor=owner, scope=scope,
        )
    assert exc.value.code == "unresolved_reference"


def test_selected_owner_restricts_legacy_sigil_access(owner, delegate, context, django_user_model):
    from apps.governance.services import bootstrap_owner

    bootstrap_owner(actor=owner)
    other = django_user_model.objects.create_superuser(username="other-superuser")
    allowed = Scope(context.roots, context.bindings, frozenset({"[REQUEST.ID]"}))
    assert resolve("[REQUEST.ID]", actor=owner, scope=context).value == 42
    assert preview("[REQUEST.ID]", actor=other, scope=context)["ok"] is False
    assert preview("[REQUEST.ID]", actor=delegate, scope=allowed)["ok"] is False


def test_literal_only_inputs_obey_designated_owner(owner, delegate, context):
    from apps.governance.services import bootstrap_owner

    bootstrap_owner(actor=owner)
    args = {"name": {"literal": "sample"}}
    types = {"name": "string"}
    assert resolve_inputs(args, parameter_types=types, actor=owner, scope=context)["name"].value == "sample"
    with pytest.raises(SigilError):
        resolve_inputs(args, parameter_types=types, actor=delegate, scope=context)
