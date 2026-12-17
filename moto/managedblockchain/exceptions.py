from moto.core.exceptions import ServiceException


class ManagedBlockchainException(ServiceException):
    pass


class BadRequestException(ManagedBlockchainException):
    code = "BadRequestException"


class InvalidRequestException(ManagedBlockchainException):
    code = "InvalidRequestException"


class ResourceNotFoundException(ManagedBlockchainException):
    code = "ResourceNotFoundException"


class ResourceAlreadyExistsException(ManagedBlockchainException):
    code = "ResourceAlreadyExistsException"


class ResourceLimitExceededException(ManagedBlockchainException):
    code = "ResourceLimitExceededException"
