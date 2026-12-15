"""Exceptions raised by the secretsmanager service."""

from moto.core.exceptions import ServiceException


class SecretsManagerClientError(ServiceException):
    pass


class ResourceNotFoundException(SecretsManagerClientError):
    code = "ResourceNotFoundException"


class SecretNotFoundException(ResourceNotFoundException):
    message = "Secrets Manager can't find the specified secret."


class SecretHasNoValueException(ResourceNotFoundException):
    message = (
        "Secrets Manager can't find the specified secret "
        "value for staging label: {version_stage}"
    )


class ClientError(SecretsManagerClientError):
    code = "InvalidParameterValue"


class InvalidParameterException(SecretsManagerClientError):
    code = "InvalidParameterException"


class ResourceExistsException(SecretsManagerClientError):
    code = "ResourceExistsException"


class InvalidRequestException(SecretsManagerClientError):
    code = "InvalidRequestException"


class SecretStageVersionMismatchException(InvalidRequestException):
    message = (
        "You provided a VersionStage that is not associated to the provided VersionId."
    )


class MalformedPolicyDocumentException(SecretsManagerClientError):
    code = "MalformedPolicyDocumentException"


class ValidationException(SecretsManagerClientError):
    code = "ValidationException"


class OperationNotPermittedOnReplica(InvalidParameterException):
    message = "Operation not permitted on a replica secret. Call must be made in primary secret's region."
