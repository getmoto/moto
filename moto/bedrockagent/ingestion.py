"""Data source configuration and sync state for Bedrock knowledge bases."""

import re
from datetime import datetime
from typing import Any

from moto.core.common_models import BaseModel
from moto.core.utils import utcnow
from moto.moto_api import state_manager
from moto.moto_api._internal import mock_random
from moto.moto_api._internal.managed_state_model import ManagedState

from .exceptions import (
    ConflictException,
    ResourceNotFoundException,
    ValidationException,
)

_JOB_MODEL = "bedrockagent::ingestion-job"
state_manager.register_default_transition(
    _JOB_MODEL, {"progression": "manual", "times": 1}
)

_SOURCE_CONFIGS = {
    "S3": "s3Configuration",
    "WEB": "webConfiguration",
    "CONFLUENCE": "confluenceConfiguration",
    "SALESFORCE": "salesforceConfiguration",
    "SHAREPOINT": "sharePointConfiguration",
    "MANAGED_KNOWLEDGE_BASE_CONNECTOR": "managedKnowledgeBaseConnectorConfiguration",
    "CUSTOM": None,
    "REDSHIFT_METADATA": None,
}

_CHUNK_CONFIGS = {
    "FIXED_SIZE": "fixedSizeChunkingConfiguration",
    "HIERARCHICAL": "hierarchicalChunkingConfiguration",
    "SEMANTIC": "semanticChunkingConfiguration",
    "NONE": None,
}


def _validate_variant(
    config: dict[str, Any], discriminator: str, variants: dict[str, str | None]
) -> None:
    value = config.get(discriminator)
    if value not in variants:
        raise ValidationException(f"Invalid {discriminator}")
    expected = variants[value]
    supplied = set(config) - {discriminator}
    if supplied != ({expected} if expected else set()):
        raise ValidationException(f"Configuration does not match {discriminator}")


def _validate_chunking(config: dict[str, Any]) -> None:
    _validate_variant(config, "chunkingStrategy", _CHUNK_CONFIGS)
    if fixed := config.get("fixedSizeChunkingConfiguration"):
        if (
            not 1 <= fixed["maxTokens"] <= 8192
            or not 1 <= fixed["overlapPercentage"] <= 99
        ):
            raise ValidationException("Invalid fixed-size chunking configuration")
    if semantic := config.get("semanticChunkingConfiguration"):
        if (
            not 1 <= semantic["maxTokens"] <= 8192
            or semantic["bufferSize"] not in (0, 1)
            or not 50 <= semantic["breakpointPercentileThreshold"] <= 99
        ):
            raise ValidationException("Invalid semantic chunking configuration")
    if hierarchical := config.get("hierarchicalChunkingConfiguration"):
        if len(hierarchical["levelConfigurations"]) != 2:
            raise ValidationException("Hierarchical chunking requires two levels")


class IngestionJob(BaseModel):
    """Poll-driven sync. This control plane does not fetch or index documents."""

    def __init__(
        self,
        knowledge_base_id: str,
        data_source_id: str,
        client_token: str | None,
        description: str | None,
    ):
        self.knowledge_base_id = knowledge_base_id
        self.data_source_id = data_source_id
        self.ingestion_job_id = mock_random.get_random_string(10)
        self.client_token = client_token
        self.description = description
        self.started_at = utcnow()
        self.updated_at = self.started_at
        self._state = ManagedState(
            _JOB_MODEL, [("STARTING", "IN_PROGRESS"), ("IN_PROGRESS", "COMPLETE")]
        )
        self.status = "STARTING"
        self.statistics = {
            "numberOfDocumentsScanned": 0,
            "numberOfMetadataDocumentsScanned": 0,
            "numberOfNewDocumentsIndexed": 0,
            "numberOfModifiedDocumentsIndexed": 0,
            "numberOfMetadataDocumentsModified": 0,
            "numberOfDocumentsDeleted": 0,
            "numberOfDocumentsFailed": 0,
            "numberOfDocumentsSkipped": 0,
        }
        self.refresh()

    def refresh(self, *, poll: bool = False) -> None:
        # Only individual GetIngestionJob polls count toward manual progression.
        # Serialization and pagination must not advance an unrelated job.
        if poll:
            self._state.advance()
        state = self._state.status
        if state is not None and state != self.status:
            self.status = state
            self.updated_at = utcnow()

    def stop(self) -> None:
        self.refresh()
        if self.status not in ("STARTING", "IN_PROGRESS"):
            raise ConflictException(f"Cannot stop ingestion job in state {self.status}")
        self._state = ManagedState(_JOB_MODEL, [("STOPPING", "STOPPED")])
        self.refresh()


class DataSource(BaseModel):
    """A connector and its job history belong to one knowledge base."""

    def __init__(
        self,
        knowledge_base_id: str,
        client_token: str | None,
        name: str,
        description: str | None,
        data_source_configuration: dict[str, Any],
        data_deletion_policy: str | None,
        server_side_encryption_configuration: dict[str, Any] | None,
        vector_ingestion_configuration: dict[str, Any] | None,
        previous: "DataSource | None" = None,
    ):
        self.knowledge_base_id = knowledge_base_id
        self.client_token = client_token
        self.name = name
        self.description = description
        self.data_source_configuration = data_source_configuration
        self.data_deletion_policy = (
            "DELETE" if data_deletion_policy is None else data_deletion_policy
        )
        self.server_side_encryption_configuration = server_side_encryption_configuration
        self.vector_ingestion_configuration = vector_ingestion_configuration
        self.status = "AVAILABLE"
        self._validate(previous)

        self.data_source_id: str = (
            previous.data_source_id if previous else mock_random.get_random_string(10)
        )
        self.updated_at = utcnow()
        self.created_at: datetime = previous.created_at if previous else self.updated_at
        self.jobs: dict[str, IngestionJob] = previous.jobs if previous else {}
        self._jobs_by_token: dict[str, IngestionJob] = (
            previous._jobs_by_token if previous else {}
        )

    @property
    def chunking(self) -> dict[str, Any] | None:
        return (self.vector_ingestion_configuration or {}).get("chunkingConfiguration")

    def _validate(self, previous: "DataSource | None") -> None:
        if not re.fullmatch(r"([0-9a-zA-Z][_-]?){1,100}", self.name):
            raise ValidationException("Invalid data source name")
        if self.data_deletion_policy not in ("DELETE", "RETAIN"):
            raise ValidationException("Invalid dataDeletionPolicy")
        _validate_variant(self.data_source_configuration, "type", _SOURCE_CONFIGS)
        if self.chunking is not None:
            _validate_chunking(self.chunking)
        if previous is not None:
            if (
                previous.data_source_configuration["type"]
                != self.data_source_configuration["type"]
            ):
                raise ValidationException("Cannot change the data source type")
            if previous.chunking != self.chunking:
                raise ValidationException("Cannot change the chunking configuration")

    def get_job(self, job_id: str) -> IngestionJob:
        if job_id not in self.jobs:
            raise ResourceNotFoundException(f"Ingestion job {job_id} not found")
        return self.jobs[job_id]

    def ensure_idle(self) -> None:
        if self.jobs:
            # Starting a job is serialized per connector. Only the most
            # recently inserted job can still be active.
            latest = next(reversed(self.jobs.values()))
            latest.refresh()
            if latest.status in ("STARTING", "IN_PROGRESS", "STOPPING"):
                raise ConflictException(
                    f"Data source {self.data_source_id} has an active ingestion job"
                )

    def start_job(
        self, client_token: str | None, description: str | None
    ) -> IngestionJob:
        if client_token and client_token in self._jobs_by_token:
            job = self._jobs_by_token[client_token]
            job.refresh()
            return job
        self.ensure_idle()
        job = IngestionJob(
            self.knowledge_base_id, self.data_source_id, client_token, description
        )
        self.jobs[job.ingestion_job_id] = job
        if client_token:
            self._jobs_by_token[client_token] = job
        return job

    def list_jobs(
        self,
        filters: list[dict[str, Any]] | None,
        sort_by: dict[str, str] | None,
    ) -> list[IngestionJob]:
        jobs = list(self.jobs.values())
        for job in jobs:
            job.refresh()
        if filters is not None:
            if len(filters) != 1:
                raise ValidationException("Specify one ingestion job filter")
            rule = filters[0]
            values = rule["values"]
            if (
                rule["attribute"] != "STATUS"
                or rule["operator"] != "EQ"
                or len(values) > 10
            ):
                raise ValidationException("Invalid ingestion job filter")
            jobs = [job for job in jobs if job.status in values]
        if sort_by is not None:
            attribute = sort_by["attribute"]
            order = sort_by["order"]
            if attribute not in ("STARTED_AT", "STATUS") or order not in (
                "ASCENDING",
                "DESCENDING",
            ):
                raise ValidationException("Invalid ingestion job sort order")
            jobs.sort(
                key=lambda job: job.started_at
                if attribute == "STARTED_AT"
                else job.status,
                reverse=order == "DESCENDING",
            )
        return jobs
