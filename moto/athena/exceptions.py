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


class NamedQueryNotFound(InvalidRequestException):
    message = "NamedQuery: {query_id} does not exist"
    AthenaErrorCode = "NAMED_QUERY_NOT_FOUND"


class PreparedStatementNotFound(AthenaException):
    code = "ResourceNotFoundException"
    message = "No Prepared Statement with statement name {statement_name} exists in WorkGroup {work_group}"
