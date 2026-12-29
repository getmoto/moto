from moto.core.exceptions import ServiceException


class XRayException(ServiceException):
    pass


class MissingParameter(XRayException):
    code = "MissingParameter"


class BadSegmentException(Exception):
    """Describes a segment that could not be processed.

    Not a service error: it is reported in the UnprocessedTraceSegments
    member of a successful PutTraceSegments response.
    """

    def __init__(
        self,
        seg_id: str | None = None,
        code: str | None = None,
        message: str | None = None,
    ):
        self.id = seg_id
        self.code = code
        self.message = message

    def __repr__(self) -> str:
        return f"<BadSegment {self.id}-{self.code}-{self.message}>"
