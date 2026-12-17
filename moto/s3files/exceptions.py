"""Exceptions raised by the s3files service."""

from moto.core.exceptions import ServiceException


class S3FilesException(ServiceException):
    def __init__(self, message: str):
        # Every error in the S3 Files model has a required errorCode member
        self.errorCode = self.code
        super().__init__(message)


class ResourceNotFoundException(S3FilesException):
    code = "ResourceNotFoundException"


class ValidationException(S3FilesException):
    code = "ValidationException"


class ConflictException(S3FilesException):
    code = "ConflictException"

    def __init__(self, message: str, resource_id: str, resource_type: str):
        self.resourceId = resource_id
        self.resourceType = resource_type
        super().__init__(message)
