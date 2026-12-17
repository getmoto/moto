"""Exceptions raised by the athena service."""

from moto.core.exceptions import ServiceException


class AthenaException(ServiceException):
    pass


class InvalidRequestException(AthenaException):
    code = "InvalidRequestException"


class MetadataException(AthenaException):
    code = "MetadataException"


class QueryStillRunning(InvalidRequestException):
    message = "Query has not yet finished. Current state: {current_status}"


class QueryExecutionNotFound(InvalidRequestException):
    message = "QueryExecution {exec_id} was not found"
