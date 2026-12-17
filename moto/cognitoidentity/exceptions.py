"""Exceptions raised by the cognitoidentity service."""

from moto.core.exceptions import ServiceException


class CognitoIdentityException(ServiceException):
    pass


class ResourceNotFoundError(CognitoIdentityException):
    code = "ResourceNotFoundException"


class InvalidNameException(CognitoIdentityException):
    code = "ValidationException"
    message = "1 validation error detected: Value '{name}' at 'identityPoolName' failed to satisfy constraint: Member must satisfy regular expression pattern: [\\w\\s+=,.@-]+"
