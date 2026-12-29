from typing import Any

from moto.core.responses import ActionResult, BaseResponse, EmptyResult
from moto.core.utils import utcnow

from .exceptions import BadSegmentException, MissingParameter
from .models import XRayBackend, xray_backends


def _duration(trace: dict[str, Any]) -> int:
    return int((trace["end_date"] - trace["start_date"]).total_seconds())


class XRayResponse(BaseResponse):
    def __init__(self) -> None:
        super().__init__(service_name="xray")
        self.automated_parameter_parsing = True

    @property
    def xray_backend(self) -> XRayBackend:
        return xray_backends[self.current_account][self.region]

    def _get_required_param(self, param_name: str) -> Any:
        value = self._get_param(param_name)
        if value is None:
            raise MissingParameter(f"Parameter {param_name} is missing")
        return value

    def put_telemetry_records(self) -> ActionResult:
        self.xray_backend.add_telemetry_records(
            telemetry_records=self._get_param("TelemetryRecords"),
            ec2_instance_id=self._get_param("EC2InstanceId"),
            hostname=self._get_param("Hostname"),
            resource_arn=self._get_param("ResourceARN"),
        )
        return EmptyResult()

    def put_trace_segments(self) -> ActionResult:
        docs = self._get_required_param("TraceSegmentDocuments")

        bad_segments = []
        for doc in docs:
            try:
                self.xray_backend.process_segment(doc)
            except BadSegmentException as bad_seg:
                bad_segments.append(bad_seg)

        result = {
            "UnprocessedTraceSegments": [
                {"Id": seg.id, "ErrorCode": seg.code, "Message": seg.message}
                for seg in bad_segments
            ]
        }
        return ActionResult(result)

    def get_trace_summaries(self) -> ActionResult:
        start_time = self._get_required_param("StartTime")
        end_time = self._get_required_param("EndTime")
        filter_expression = self._get_param("FilterExpression")

        traces = self.xray_backend.get_trace_summary(
            start_time, end_time, filter_expression
        )

        summaries = []
        for trace in traces:
            segments = trace["segments"]
            # Most of these values are guesses or not implemented yet
            summaries.append(
                {
                    "Annotations": {},
                    "Duration": _duration(trace),
                    "HasError": any("error" in seg.misc for seg in segments),
                    "HasFault": any("fault" in seg.misc for seg in segments),
                    "HasThrottle": any("throttle" in seg.misc for seg in segments),
                    "Http": {},
                    "Id": trace["trace_id"],
                    "IsPartial": False,
                    "ResponseTime": 1,
                    "ServiceIds": [],
                    "Users": [],
                }
            )

        result = {
            "ApproximateTime": utcnow(),
            "TracesProcessedCount": len(summaries),
            "TraceSummaries": summaries,
        }
        return ActionResult(result)

    def batch_get_traces(self) -> ActionResult:
        trace_ids = self._get_required_param("TraceIds")

        traces, unprocessed_ids = self.xray_backend.get_trace_ids(trace_ids)

        result = {
            "Traces": [
                {
                    "Duration": _duration(trace),
                    "Id": trace["trace_id"],
                    "Segments": [
                        {"Id": segment.id, "Document": segment.raw}
                        for segment in trace["segments"]
                    ],
                }
                for trace in traces
            ],
            "UnprocessedTraceIds": unprocessed_ids,
        }
        return ActionResult(result)

    # Just a dummy response for now
    def get_service_graph(self) -> ActionResult:
        start_time = self._get_required_param("StartTime")
        end_time = self._get_required_param("EndTime")

        result = {"StartTime": start_time, "EndTime": end_time, "Services": []}
        return ActionResult(result)

    # Just a dummy response for now
    def get_trace_graph(self) -> ActionResult:
        self._get_required_param("TraceIds")
        return ActionResult({"Services": []})
