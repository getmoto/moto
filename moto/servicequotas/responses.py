"""Handles incoming servicequotas requests, invokes methods, returns responses."""

from moto.core.responses import ActionResult, BaseResponse

from .models import ServiceQuotasBackend, servicequotas_backends


class ServiceQuotasResponse(BaseResponse):
    """Handler for ServiceQuotas requests and responses."""

    def __init__(self) -> None:
        super().__init__(service_name="service-quotas")
        self.automated_parameter_parsing = True

    @property
    def backend(self) -> ServiceQuotasBackend:
        """Return backend instance specific for this region."""
        return servicequotas_backends[self.current_account][self.region]

    def list_aws_default_service_quotas(self) -> ActionResult:
        service_code = self._get_param("ServiceCode")
        quotas = self.backend.list_aws_default_service_quotas(service_code)
        return ActionResult({"Quotas": quotas})

    def get_service_quota(self) -> ActionResult:
        service_code = self._get_param("ServiceCode")
        quota_code = self._get_param("QuotaCode")
        quota = self.backend.get_service_quota(
            service_code=service_code,
            quota_code=quota_code,
        )
        return ActionResult({"Quota": quota})
