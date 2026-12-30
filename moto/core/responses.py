from __future__ import annotations

import gzip
import inspect
import json
import logging
import os
import re
from collections import ChainMap, OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import (
    Any,
    TypeVar,
    cast,
)
from urllib.parse import parse_qs, parse_qsl, urlparse

from botocore.model import OperationNotFoundError
from werkzeug.exceptions import HTTPException
from werkzeug.http import http_date

from moto import settings
from moto.core.authorization import ActionAuthenticatorMixin
from moto.core.common_types import TYPE_IF_NONE, TYPE_RESPONSE
from moto.core.exceptions import InvalidToken, ServiceException
from moto.core.model import OperationModel, ServiceModel
from moto.core.parse import PROTOCOL_PARSERS, XFormedDict
from moto.core.request import Request, determine_request_protocol
from moto.core.routing import NotFound, get_service_router
from moto.core.serialize import (
    ResponseSerializer,
    XFormedAttributePicker,
    get_serializer_class,
    never_return,
)
from moto.core.utils import (
    camelcase_to_underscores,
    get_pagination_model,
    get_service_model,
    get_value,
    set_value,
    utcnow,
)
from moto.utilities.aws_headers import gen_amzn_requestid_long
from moto.utilities.constants import APPLICATION_CBOR
from moto.utilities.paginator import paginate
from moto.utilities.utils import get_partition

log = logging.getLogger(__name__)


ResponseShape = TypeVar("ResponseShape", bound="BaseResponse")

boto3_service_name = {"awslambda": "lambda"}


@dataclass
class ActionContext:
    service_model: ServiceModel
    operation_model: OperationModel
    serializer_class: type[ResponseSerializer]
    response: BaseResponse


class ActionResult:
    """Wrapper class for serializable results returned from `responses.py` methods."""

    def __init__(self, result: object) -> None:
        self._result = result

    @property
    def result(self) -> object:
        return self._result

    def execute_result(self, context: ActionContext) -> TYPE_RESPONSE:
        """
        Execute the result in the context of the given service and operation model.
        This is a placeholder for any logic that might be needed to process the result
        based on the service and operation context.
        """
        serializer_cls = context.serializer_class
        response_transformers = getattr(
            context.response, "RESPONSE_KEY_PATH_TO_TRANSFORMER", None
        )
        value_picker = XFormedAttributePicker(
            response_transformers=response_transformers
        )
        serializer = serializer_cls(
            operation_model=context.operation_model,
            pretty_print=settings.PRETTIFY_RESPONSES,
            value_picker=value_picker,
        )
        serialized = serializer.serialize(self.result)
        return serialized["status_code"], serialized["headers"], serialized["body"]  # type: ignore[return-value]


# A botocore output_token is a JMESPath expression.  These are the forms the
# server needs to handle (see PaginatedResult._parse_output_token).
_PLAIN_TOKEN_PATH = re.compile(r"^[A-Za-z0-9_.]+$")
_LAST_ITEM_TOKEN_PATH = re.compile(r"^[A-Za-z0-9_.]+\[-1\]\.(?P<attr>[A-Za-z0-9_]+)$")


class PaginatedResult(ActionResult):
    @staticmethod
    def _parse_output_token(expression: Any) -> tuple[str | None, str | None]:
        """Split a botocore output_token into (write_path, marker_attribute).

        - ``NextToken``: the server writes the token to this field.
        - ``Shards[-1].ShardId``: the client reads the token from the last
          item of the page, so the server writes nothing and the token is a
          marker taken from the item's ``ShardId`` attribute.
        - ``NextMarker || Contents[-1].Key``: both of the above.
        """
        if not isinstance(expression, str):
            raise NotImplementedError(
                f"Multiple output tokens are not supported: {expression}"
            )
        write_path = None
        marker_attribute = None
        for part in (p.strip() for p in expression.split("||")):
            last_item = _LAST_ITEM_TOKEN_PATH.match(part)
            if last_item:
                marker_attribute = last_item.group("attr")
            elif _PLAIN_TOKEN_PATH.match(part) and write_path is None:
                write_path = part
            else:
                raise NotImplementedError(
                    f"Unsupported output_token expression: {expression}"
                )
        return write_path, marker_attribute

    @staticmethod
    def _invalid_token_exception(
        error: str | dict[str, str], exc: InvalidToken
    ) -> ServiceException:
        """Build the error for an invalid token from the ``invalid_token_error`` config.

        This is either an error code, or a dict with the ``code``, an optional
        ``message`` and any other members of the error shape, e.g.::

            {"code": "InvalidArgument", "message": "...", "ArgumentName": "..."}
        """
        if isinstance(error, str):
            return ServiceException(error, exc.message)
        details = dict(error)
        code = details.pop("code")
        message = details.pop("message", exc.message)
        service_exception = ServiceException(code, message)
        for member, value in details.items():
            setattr(service_exception, member, value)
        return service_exception

    def execute_result(self, context: ActionContext) -> TYPE_RESPONSE:
        service_name = str(context.service_model.service_name)
        operation_name = str(context.operation_model.name)
        # Copy so the derived defaults below don't modify the cached model
        paging_config = dict(get_pagination_model(service_name)[operation_name])
        paging_config.setdefault("limit_default", 100)
        invalid_token_error = paging_config.pop("invalid_token_error", None)
        token_write_path, marker_attribute = self._parse_output_token(
            paging_config["output_token"]
        )
        if marker_attribute:
            paging_config.setdefault("token_strategy", "marker")
            paging_config.setdefault("unique_attribute", marker_attribute)
        pagination_model = {operation_name: paging_config}

        kwargs = context.response.params
        if isinstance(kwargs, XFormedDict):
            kwargs = kwargs.original_dict()

        # A paginator may declare multiple result keys for parallel lists
        # (e.g. Glue ListSessions returns both `Ids` and `Sessions`).
        # Each list is paginated independently using the same config, so the lists
        # must match item-for-item with `unique_attribute` returning the same value
        # for corresponding items.
        result_keys = paging_config["result_key"]
        if isinstance(result_keys, str):
            result_keys = [result_keys]
        next_token = None
        for result_key in result_keys:

            def get_result_to_paginate(_key: str = result_key, **_: Any) -> Any:
                return get_value(self._result, _key)

            get_result_to_paginate.__name__ = operation_name
            paginator = paginate(pagination_model)(get_result_to_paginate)
            try:
                paginated_results, next_token = paginator(**kwargs)
            except InvalidToken as exc:
                if invalid_token_error is None:
                    raise
                raise self._invalid_token_exception(invalid_token_error, exc) from exc
            set_value(self._result, result_key, paginated_results)
        if token_write_path:
            set_value(self._result, token_write_path, next_token)
        # Some paginators declare a boolean flag indicating whether more
        # results are available (e.g. Kinesis ListStreams `HasMoreStreams`).
        more_results = paging_config.get("more_results")
        if more_results:
            set_value(self._result, more_results, next_token is not None)
        return super().execute_result(context)


class EmptyResult(ActionResult):
    """A special ActionResult that represents an empty result."""

    def __init__(self) -> None:
        super().__init__(None)


class BaseResponse(ActionAuthenticatorMixin):
    PROTOCOL_PARSER_MAP_TYPE: Any = dict
    RESPONSE_KEY_PATH_TO_TRANSFORMER: dict[str, Callable[[Any], Any]] = {}

    default_region = "us-east-1"
    # to extract region, use [^.]
    # Note that the URL region can be anything, thanks to our MOTO_ALLOW_NONEXISTENT_REGION-config - so we can't have a very specific regex
    region_regex = re.compile(r"\.(?P<region>[^.]+)\.amazonaws\.com")
    region_from_useragent_regex = re.compile(
        r"region/(?P<region>[a-z]{2}-[a-z]+-\d{1})"
    )
    access_key_regex = re.compile(
        r"AWS.*(?P<access_key>(?<![A-Z0-9])[A-Z0-9]{20}(?![A-Z0-9]))[:/]"
    )

    #: Keep the incoming body as bytes, instead of decoding it to a string
    use_raw_body = False

    def __init__(self, service_name: str | None = None):
        super().__init__()
        self.service_name = service_name
        self.allow_request_decompression = True
        self.automated_parameter_parsing = False

    @property
    def boto3_service_name(self) -> str:
        if self.service_name is None:
            return ""
        return boto3_service_name.get(self.service_name, self.service_name)

    @classmethod
    def dispatch(cls, *args: Any, **kwargs: Any) -> Any:  # type: ignore[misc]
        return cls()._dispatch(*args, **kwargs)

    def decompress_request_body(self, request: Request) -> None:
        # https://github.com/getmoto/moto/issues/6692
        # Content coming from SDK's can be GZipped for performance reasons
        if request.content_encoding == "gzip" and self.allow_request_decompression:
            request.stream = gzip.GzipFile(fileobj=request.stream)  # type: ignore[assignment]
            request.get_data(parse_form_data=True)

    def setup_class(
        self,
        request: Request,
        full_url: str | None = None,
        headers: Any = None,
        use_raw_body: bool | None = None,
    ) -> None:
        """
        full_url and headers are carried by the request itself.  They remain
        parameters for the callers that pass them through explicitly.

        use_raw_body overrides the class-level default for a single call.
        """
        use_raw_body = self.use_raw_body if use_raw_body is None else use_raw_body
        if request.mimetype == APPLICATION_CBOR:
            # Binary body, which must not be decoded or parsed as a querystring
            use_raw_body = True
        # Only a real WSGI server supplies its own Date header - in every other
        # mode moto is the entire stack and has to supply it itself.  This used
        # to be inferred from the type name, which stopped working once every
        # mode started handing us the same normalized Request.
        self.is_werkzeug_request = request.from_wsgi_server
        full_url = request.raw_url if full_url is None else full_url
        headers = request.headers if headers is None else headers
        self.decompress_request_body(request)
        self.normalized_request = request
        self.parsed_url = urlparse(full_url)
        querystring: dict[str, Any] = OrderedDict()
        self.body: Any = request.data

        # TODO: self.form_data is only used by s3 and can be replaced with self.normalized_request.values
        self.form_data = request.form
        for key, value in request.form.items():
            querystring[key] = [value]

        # TODO: This is all s3 only and can be removed and fixed in s3.
        if "key" in request.form:
            if "file" in request.form:
                self.body = request.form["file"]
            else:
                # Body comes through as part of the form, if no content-type is set on the PUT-request
                # form = ImmutableMultiDict([('some data 123 321', '')])
                form = request.form
                for k, _ in form.items():
                    self.body = k
        if request.files:
            for _, uploaded in request.files.items():
                self.body = uploaded.stream.read()
                uploaded.stream.close()
            if querystring.get("key"):
                filename = os.path.basename(request.files["file"].filename or "")
                querystring["key"] = [
                    querystring["key"][0].replace("${filename}", filename)
                ]

        if hasattr(self.body, "read"):
            self.body = self.body.read()
        self.raw_body = self.body

        if isinstance(self.body, bytes) and not use_raw_body:
            self.body = self.body.decode("utf-8")

        if not querystring:
            querystring.update(parse_qs(self.parsed_url.query, keep_blank_values=True))
        if not querystring:
            if self.body and not use_raw_body:
                try:
                    querystring.update(
                        OrderedDict(
                            (key, [value])
                            for key, value in parse_qsl(
                                self.body, keep_blank_values=True
                            )
                        )
                    )
                except (UnicodeEncodeError, UnicodeDecodeError, AttributeError):
                    pass  # ignore encoding errors, as the body may not contain a legitimate querystring
        if not querystring:
            querystring.update(headers)

        self.uri = full_url

        self.path = self.parsed_url.path
        self.raw_path = request.raw_path

        self.querystring = querystring
        self.data = querystring
        self.method = request.method
        self.region = self.get_region_from_url(request, full_url)
        self.partition = get_partition(self.region)
        self.uri_match: dict[str, Any] = {}

        if "host" not in request.headers:
            # request.headers is an immutable view over the WSGI environ, so the
            # fallback has to be written to the environ itself.
            request.environ["HTTP_HOST"] = self.parsed_url.netloc

        # Typed loosely on purpose: services reach into this for arbitrary x-amz-* values
        # TODO: normalize headers type.
        self.headers: Any = request.headers
        self.response_headers = {
            "server": "amazon.com",
        }
        if not self.is_werkzeug_request:
            self.response_headers["date"] = http_date(utcnow())

        if self.automated_parameter_parsing and self._get_action():
            self.parse_parameters(request)

        # Register visit with IAM
        from moto.iam.models import mark_account_as_visited

        self.access_key = self.get_access_key()
        self.current_account = self.get_current_account()
        mark_account_as_visited(
            account_id=self.current_account,
            access_key=self.access_key,
            service=self.service_name,  # type: ignore[arg-type]
            region=self.region,
        )

    def get_region_from_url(self, request: Any, full_url: str) -> str:
        url_match = self.region_regex.search(full_url)
        user_agent_match = self.region_from_useragent_regex.search(
            request.headers.get("User-Agent", "")
        )
        if url_match:
            region = url_match.group(1)
        elif user_agent_match:
            region = user_agent_match.group(1)
        elif (
            "Authorization" in request.headers
            and "AWS4" in request.headers["Authorization"]
        ):
            region = request.headers["Authorization"].split(",")[0].split("/")[2]
        else:
            region = self.default_region
        return region

    def get_access_key(self) -> str:
        """
        Returns the access key id used in this request as the current user id
        """
        if "Authorization" in self.headers:
            match = self.access_key_regex.search(self.headers["Authorization"])
            if match:
                return match.group(1)

        if self.querystring.get("AWSAccessKeyId"):
            return self.querystring["AWSAccessKeyId"][0]
        else:
            return "AKIAEXAMPLE"

    def get_current_account(self) -> str:
        # PRIO 1: Check if we have a Environment Variable set
        if "MOTO_ACCOUNT_ID" in os.environ:
            return os.environ["MOTO_ACCOUNT_ID"]

        # PRIO 2: Check if we have a specific request header that specifies the Account ID
        if "x-moto-account-id" in self.headers:
            return self.headers["x-moto-account-id"]

        # PRIO 3: Use the access key to get the Account ID
        # PRIO 4: This method will return the default Account ID as a last resort
        from moto.iam.models import get_account_id_from

        return get_account_id_from(self.get_access_key())

    def _dispatch(
        self, request: Request, full_url: str | None = None, headers: Any = None
    ) -> TYPE_RESPONSE:
        self.setup_class(request, full_url, headers)
        return self.call_action()

    def _get_action_from_request(self, request: Request) -> str:
        try:
            service_router = get_service_router(self.boto3_service_name)
            operation, uri_params = service_router.match(request)
            self.uri_match = uri_params
            return operation.name
        except (NotFound, NotImplementedError):
            pass
        return None  # type: ignore[return-value]

    def _get_action(self) -> str:
        return self._get_action_from_request(self.normalized_request)

    def _get_iam_action(self) -> str:
        # While most API calls match their IAM permission name directly,
        # some do not (notably S3), so we provide an overridable method
        # here to handle those cases.
        return self._get_action()

    def parse_parameters(self, request: Request) -> None:
        service_model = get_service_model(self.boto3_service_name)
        operation_model = service_model.operation_model(self._get_action())
        protocol = determine_request_protocol(service_model, request)
        parser_cls = PROTOCOL_PARSERS[protocol]
        parser = parser_cls(operation_model, map_type=self.PROTOCOL_PARSER_MAP_TYPE)
        parsed = parser.parse(
            {
                "method": request.method,
                "values": request.values,
                "headers": request.headers,
                "body": request.data,
                "url_path": request.path,
                "url_params": self.uri_match,
            }
        )
        self.params = cast(Any, parsed)

    def determine_response_protocol(self, service_model: ServiceModel) -> str:
        protocol = determine_request_protocol(service_model, self.normalized_request)
        if protocol == "query" and self.request_json:
            protocol = "query-json"
        return protocol

    def serialized(self, action_result: ActionResult) -> TYPE_RESPONSE:
        service_model = get_service_model(self.boto3_service_name)
        try:
            operation_model = service_model.operation_model(self._get_action())
        except OperationNotFoundError:
            assert isinstance(action_result.result, Exception)
            operation_model = OperationModel({}, service_model)
        protocol = self.determine_response_protocol(service_model)
        serializer_cls = get_serializer_class(service_model.service_name, protocol)
        context = ActionContext(service_model, operation_model, serializer_cls, self)
        status_code, headers, body = action_result.execute_result(context)
        headers.update(self.response_headers)
        return status_code, headers, body

    def call_action(self) -> TYPE_RESPONSE:
        headers = self.response_headers
        if hasattr(self, "_determine_resource"):
            resource = self._determine_resource()
        else:
            resource = "*"

        try:
            self._authenticate_and_authorize_normal_action(resource)
        except HTTPException as http_error:
            response = http_error.description, {"status": http_error.code}
            status, headers, body = self._transform_response(headers, response)
            headers, body = self._enrich_response(headers, body)

            return status, headers, body

        action = camelcase_to_underscores(self._get_action())
        # The action is None when the request matches no operation
        if action and inspect.isfunction(getattr(self.__class__, action, None)):
            method = getattr(self, action)
            try:
                response = method()
                if isinstance(response, ActionResult):
                    ar_status, ar_headers, ar_body = self.serialized(response)
                    ar_headers["status"] = ar_status
                    response = ar_body, ar_headers  # type: ignore[assignment]
            except ServiceException as e:
                se_status, se_headers, se_body = self.serialized(ActionResult(e))
                se_headers["status"] = se_status
                response = se_body, se_headers  # type: ignore[assignment]
            except HTTPException as http_error:
                response_headers: dict[str, str | int] = dict(
                    http_error.get_headers() or []
                )
                response_headers["status"] = http_error.code  # type: ignore[assignment]
                response = http_error.description, response_headers  # type: ignore[assignment]

            if isinstance(response, str):
                status = 200
                body = response
            else:
                status, headers, body = self._transform_response(headers, response)

            headers, body = self._enrich_response(headers, body)

            return status, headers, body

        if not action:
            return 404, headers, ""

        raise NotImplementedError(f"The {action} action has not been implemented")

    @staticmethod
    def _transform_response(headers: dict[str, str], response: Any) -> TYPE_RESPONSE:  # type: ignore[misc]
        if response is None:
            response = "", {}
        if len(response) == 2:
            body, new_headers = response
        else:
            status, new_headers, body = response
        status = int(new_headers.get("status", 200))
        headers.update(new_headers)
        return status, headers, body

    @staticmethod
    def _enrich_response(  # type: ignore[misc]
        headers: dict[str, str], body: Any
    ) -> tuple[dict[str, str], Any]:
        # Cast status to string
        if "status" in headers:
            headers["status"] = str(headers["status"])
        # add request id
        request_id = gen_amzn_requestid_long(headers)

        # Update request ID in XML
        try:
            body = re.sub(r"(?<=<RequestId>).*(?=<\/RequestId>)", request_id, body)
        except Exception:  # Will just ignore if it cant work
            pass
        return headers, body

    def _get_param(self, param_name: str, if_none: Any = None) -> Any:
        if self.automated_parameter_parsing:
            params = ChainMap(self.params, self.uri_match)
            return get_value(params, param_name, default=if_none)

        val = self.querystring.get(param_name)
        if val is not None:
            return val[0]

        # try to get json body parameter
        if self.body is not None:
            try:
                return json.loads(self.body)[param_name]
            except (ValueError, KeyError, TypeError):
                pass
        # try to get path parameter
        if self.uri_match:
            try:
                val = self.uri_match[param_name]
                return val
            except KeyError:
                # do nothing if param is not found
                pass
        return if_none

    def _get_int_param(
        self,
        param_name: str,
        if_none: TYPE_IF_NONE = None,  # type: ignore[assignment]
    ) -> int | TYPE_IF_NONE:
        val = self._get_param(param_name)
        if val is not None:
            return int(val)
        return if_none

    def _get_float_param(
        self,
        param_name: str,
        if_none: TYPE_IF_NONE = None,  # type: ignore[assignment]
    ) -> float | TYPE_IF_NONE:
        val = self._get_param(param_name)
        if val is not None:
            return float(val)
        return if_none

    def _get_bool_param(
        self,
        param_name: str,
        if_none: TYPE_IF_NONE = None,  # type: ignore[assignment]
    ) -> bool | TYPE_IF_NONE:
        val = self._get_param(param_name)
        if val is not None:
            val = str(val)
            if val.lower() == "true":
                return True
            elif val.lower() == "false":
                return False
        return if_none

    def _get_params(self) -> dict[str, Any]:
        return self.params

    @property
    def request_json(self) -> bool:
        return "JSON" in self.querystring.get("ContentType", [])

    def _include_in_response(self, response_key_path: str) -> None:
        self.RESPONSE_KEY_PATH_TO_TRANSFORMER[response_key_path] = lambda x: x

    def _exclude_from_response(self, response_key_path: str) -> None:
        self.RESPONSE_KEY_PATH_TO_TRANSFORMER[response_key_path] = never_return
