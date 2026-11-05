from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Mapping

    import pytest

########################################################################################

# template tests for endpoints rudi took over with a different contract. Each one
# has a rudi counterpart covering the same behavior, named in its reason.
# Deselecting them, instead of editing the template's test files, keeps factory
# merges free of conflicts in `api_tests`.

REPLACED_TEMPLATE_TESTS: Final[Mapping[str, str]] = dict.fromkeys(
    (
        "test_api/test_accounts.py::test_register_is_public",
        "test_api/test_accounts.py::test_register_hashes_the_password",
        "test_api/test_accounts.py::test_register_never_echoes_the_password",
        "test_api/test_accounts.py::test_register_rejects_mismatched_passwords",
        "test_api/test_accounts.py::test_register_rejects_weak_passwords",
        "test_api/test_accounts.py::test_register_rejects_duplicate_usernames",
        "test_api/test_accounts.py::test_register_rejects_invalid_email",
        "test_api/test_accounts.py::test_register_rejects_a_non_client_group",
        "test_api/test_accounts.py::test_register_normalizes_the_username",
        "test_api/test_email.py::test_registration_waits_for_the_confirmed_address",
    ),
    "/auth/register/ is rudi's registration; see rudi_tests/test_api/test_register.py",
)

# template tests for the `/auth/mobile/*` endpoints, which rudi does not expose:
# the app is web-only. Exact node ids, so a route removed by accident still fails.
MOBILE_TEMPLATE_TESTS: Final[Mapping[str, str]] = dict.fromkeys(
    (
        "test_api/test_auth.py::test_logged_out_token_is_rejected",
        "test_api/test_auth.py::test_mobile_login_pairs_share_session",
        "test_api/test_auth.py::test_mobile_login_rejects_bad_password",
        "test_api/test_auth.py::test_mobile_login_rejects_extra_fields",
        "test_api/test_auth.py::test_mobile_login_rejects_inactive_user",
        "test_api/test_auth.py::test_mobile_login_rejects_unknown_user",
        "test_api/test_auth.py::test_mobile_login_returns_tokens_and_user",
        "test_api/test_auth.py::test_mobile_login_sets_no_cookies",
        "test_api/test_auth.py::test_mobile_login_validates_body[body0-body.username]",
        "test_api/test_auth.py::test_mobile_login_validates_body[body1-body.password]",
        "test_api/test_auth.py::test_mobile_login_validates_body[body2-body.username]",
        "test_api/test_auth.py::test_mobile_login_validates_body[body3-body.password]",
        "test_api/test_auth.py::test_mobile_logout_accepts_empty_body",
        "test_api/test_auth.py::test_mobile_logout_blocklists_the_session",
        "test_api/test_auth.py::test_mobile_logout_ignores_invalid_tokens",
        "test_api/test_auth.py::test_mobile_refresh_consumes_the_refresh_token",
        "test_api/test_auth.py::test_mobile_refresh_rejects_an_access_token",
        "test_api/test_auth.py::test_mobile_refresh_rejects_inactive_subject",
        "test_api/test_auth.py::test_mobile_refresh_requires_a_refresh_token",
        "test_api/test_auth.py::test_mobile_refresh_rotates_the_pair",
        "test_api/test_auth.py::test_mobile_verify_accepts_a_live_token",
        "test_api/test_auth.py::test_mobile_verify_rejects_a_revoked_token",
        "test_api/test_auth.py::test_mobile_verify_rejects_type_mismatch",
        "test_api/test_auth.py::test_mobile_verify_validates_the_type",
        "test_api/test_meta.py::test_auth_endpoints_use_strict_throttling[auth-mobile-login]",
        "test_api/test_meta.py::test_auth_endpoints_use_strict_throttling[auth-mobile-logout]",
        "test_api/test_meta.py::test_malformed_json_body",
        "test_api/test_meta.py::test_openapi_document_covers_every_route",
        "test_api/test_meta.py::test_openapi_requires_csrf_on_web_auth_endpoints",
        "test_api/test_meta.py::test_unsupported_content_type",
        "test_api/test_twofactor.py::test_mobile_login_issues_a_challenge_when_enabled",
        "test_api/test_twofactor.py::test_mobile_two_factor_exchanges_the_challenge_for_tokens",
        "test_api/test_twofactor.py::test_mobile_two_factor_rejects_an_invalid_code",
        "test_api/test_twofactor.py::test_mobile_two_factor_rejects_a_spent_challenge",
        "test_api/test_twofactor.py::test_recovery_code_is_single_use",
        "test_api/test_twofactor.py::test_second_factor_accepts_a_recovery_code",
    ),
    "mobile endpoints are not exposed in rudi",
)

DESELECTED_TEMPLATE_TESTS: Final[Mapping[str, str]] = (
    REPLACED_TEMPLATE_TESTS | MOBILE_TEMPLATE_TESTS
)

########################################################################################


def pytest_collection_modifyitems(
    config: pytest.Config,
    items: list[pytest.Item],
) -> None:
    replaced: list[pytest.Item] = [
        item
        for item in items
        if item.nodeid.removeprefix("src/api_tests/") in DESELECTED_TEMPLATE_TESTS
    ]

    if not replaced:
        return

    config.hook.pytest_deselected(items=replaced)

    items[:] = [item for item in items if item not in replaced]
