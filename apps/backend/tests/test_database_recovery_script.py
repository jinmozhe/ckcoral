import pytest

from scripts.verify_local_database_recovery import assert_safe_database_name, parse_test_database_url


def test_parse_test_database_url_accepts_isolated_local_database() -> None:
    target = parse_test_database_url("postgresql+asyncpg://tester:secret@localhost:5433/ckcoral_recovery_test")

    assert target.hostname == "localhost"
    assert target.port == 5433
    assert target.username == "tester"
    assert target.database == "ckcoral_recovery_test"
    assert target.url_for("ckcoral_restore_test").endswith("/ckcoral_restore_test")


@pytest.mark.parametrize(
    "url",
    [
        None,
        "postgresql://tester:secret@localhost/ckcoral_test",
        "postgresql+asyncpg://tester:secret@database.example.com/ckcoral_test",
        "postgresql+asyncpg://tester@localhost/ckcoral_test",
        "postgresql+asyncpg://tester:secret@localhost/ckcoral_dev",
    ],
)
def test_parse_test_database_url_rejects_unsafe_targets(url: str | None) -> None:
    with pytest.raises(ValueError):
        parse_test_database_url(url)


@pytest.mark.parametrize("name", ["ckcoral_test", "a1_test", "recovery_case_test"])
def test_safe_database_names_are_accepted(name: str) -> None:
    assert_safe_database_name(name, "database")


@pytest.mark.parametrize("name", ["ckcoral_dev", "_test", "ckcoral_test", "ckcoral-test", "1ckcoral_test"])
def test_unsafe_database_names_are_rejected(name: str) -> None:
    with pytest.raises(ValueError):
        assert_safe_database_name(name, "database")
