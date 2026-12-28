import pytest

from moto.core.exceptions import InvalidToken
from moto.core.responses import PaginatedResult


@pytest.mark.parametrize(
    "expression,expected",
    [
        ("NextToken", ("NextToken", None)),
        ("DistributionList.NextMarker", ("DistributionList.NextMarker", None)),
        ("StreamDescription.Shards[-1].ShardId", (None, "ShardId")),
        ("NextMarker || Contents[-1].Key", ("NextMarker", "Key")),
    ],
)
def test_parse_output_token(
    expression: str, expected: tuple[str | None, str | None]
) -> None:
    assert PaginatedResult._parse_output_token(expression) == expected


@pytest.mark.parametrize(
    "expression",
    [
        ["NextKeyMarker", "NextUploadIdMarker"],
        "Items[0].Id",
        "length(Items)",
    ],
)
def test_parse_output_token_unsupported(expression: object) -> None:
    with pytest.raises(NotImplementedError):
        PaginatedResult._parse_output_token(expression)


def test_invalid_token_exception_from_code() -> None:
    invalid_token = InvalidToken("Invalid token")
    exc = PaginatedResult._invalid_token_exception(
        "InvalidNextTokenException", invalid_token
    )
    assert exc.code == "InvalidNextTokenException"
    assert exc.message == invalid_token.message


def test_invalid_token_exception_from_dict() -> None:
    error = {
        "code": "InvalidArgument",
        "message": "The continuation token provided is incorrect",
        "ArgumentName": "continuation-token",
    }
    exc = PaginatedResult._invalid_token_exception(error, InvalidToken("Invalid token"))
    assert exc.code == "InvalidArgument"
    assert exc.message == "The continuation token provided is incorrect"
    assert exc.ArgumentName == "continuation-token"  # type: ignore[attr-defined]
    # The config is not modified
    assert error["code"] == "InvalidArgument"

    invalid_token = InvalidToken("Invalid token")
    exc = PaginatedResult._invalid_token_exception(
        {"code": "InvalidArgument"}, invalid_token
    )
    assert exc.message == invalid_token.message
