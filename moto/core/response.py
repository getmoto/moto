from __future__ import annotations

from typing import TYPE_CHECKING, Any

from werkzeug.datastructures import Headers
from werkzeug.wrappers import Response as WerkzeugResponse

if TYPE_CHECKING:
    from _typeshed.wsgi import WSGIEnvironment


class Response(WerkzeugResponse):
    """Moto customizations for Werkzeug response handling."""

    def __init__(
        self,
        response: Any = None,
        status: Any = None,
        headers: Any = None,
        **kwargs: Any,
    ) -> None:
        # Save our Content-Length header in case Werkzeug removes it.
        self._original_content_length = Headers(headers).get("Content-Length")
        super().__init__(response, status, headers, **kwargs)

    def get_wsgi_headers(self, environ: WSGIEnvironment) -> Headers:
        headers = super().get_wsgi_headers(environ)
        status = self.status_code
        # Werkzeug removes the entity headers of a 304 Not Modified response,
        # following RFC 2616.  AWS follows the newer RFC 7232, which requires
        # a 304 response to include the same headers as a 200 response.
        if status == 304:
            headers_to_keep = {"last-modified"}
            for name, value in self.headers.items():
                if name.lower() in headers_to_keep and name not in headers:
                    headers.add(name, value)
        # Werkzeug sets the Content-Length header based on the response body,
        # which is empty for a HEAD request.  Restore the original value if set.
        elif (
            environ.get("REQUEST_METHOD") == "HEAD"
            and self._original_content_length is not None
            and status >= 200
            and status != 204
        ):
            headers["Content-Length"] = self._original_content_length
        return headers
