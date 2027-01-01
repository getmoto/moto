"""Data source and ingestion job tests using the Bedrock Agents control plane."""

import re
from datetime import datetime
from uuid import uuid4

import boto3
import pytest
from botocore.exceptions import ClientError

from moto import mock_aws
from moto.moto_api import state_manager

S3 = {
    "type": "S3",
    "s3Configuration": {
        "bucketArn": "arn:aws:s3:::manuals",
        "inclusionPrefixes": ["public/"],
    },
}
CHUNKING = {
    "chunkingConfiguration": {
        "chunkingStrategy": "FIXED_SIZE",
        "fixedSizeChunkingConfiguration": {"maxTokens": 256, "overlapPercentage": 10},
    }
}
ENCRYPTION = {
    "kmsKeyArn": "arn:aws:kms:us-east-1:123456789012:key/00000000-1111-2222-3333-444444444444"
}


@pytest.fixture
def client():
    with mock_aws():
        yield boto3.client("bedrock-agent", region_name="us-east-1")


def create_kb(client):
    response = client.create_knowledge_base(
        name="manuals",
        roleArn="arn:aws:iam::123456789012:role/BedrockKnowledgeBaseRole",
        knowledgeBaseConfiguration={
            "type": "VECTOR",
            "vectorKnowledgeBaseConfiguration": {
                "embeddingModelArn": "arn:aws:bedrock:us-east-1::foundation-model/amazon.titan-embed-text-v2:0"
            },
        },
        storageConfiguration={
            "type": "OPENSEARCH_SERVERLESS",
            "opensearchServerlessConfiguration": {
                "collectionArn": "arn:aws:aoss:us-east-1:123456789012:collection/manuals",
                "vectorIndexName": "manuals",
                "fieldMapping": {
                    "vectorField": "vector",
                    "textField": "text",
                    "metadataField": "metadata",
                },
            },
        },
    )
    return response["knowledgeBase"]["knowledgeBaseId"]


def source_key(source):
    return {k: source[k] for k in ("knowledgeBaseId", "dataSourceId")}


def job_key(job):
    return {**source_key(job), "ingestionJobId": job["ingestionJobId"]}


def create_source(client, kb, name="manuals", **kwargs):
    response = client.create_data_source(
        knowledgeBaseId=kb, name=name, dataSourceConfiguration=S3, **kwargs
    )
    assert response["ResponseMetadata"]["HTTPStatusCode"] == 200
    return response["dataSource"]


@pytest.fixture
def source(client):
    return create_source(client, create_kb(client))


def test_create_and_get_data_source(client):
    kb = create_kb(client)
    options = {
        "description": "Public manuals",
        "dataDeletionPolicy": "RETAIN",
        "serverSideEncryptionConfiguration": ENCRYPTION,
        "vectorIngestionConfiguration": CHUNKING,
    }
    created = create_source(client, kb, **options)
    assert re.fullmatch("[a-zA-Z0-9]{10}", created["dataSourceId"])
    assert isinstance(created["createdAt"], datetime)
    assert created["updatedAt"] == created["createdAt"]
    assert created == {
        **options,
        "knowledgeBaseId": kb,
        "dataSourceId": created["dataSourceId"],
        "name": "manuals",
        "dataSourceConfiguration": S3,
        "status": "AVAILABLE",
        "createdAt": created["createdAt"],
        "updatedAt": created["updatedAt"],
    }
    fetched = client.get_data_source(**source_key(created))["dataSource"]
    assert fetched == created


def assert_error(exc, name, status, message=None):
    response = exc.value.response
    assert response["ResponseMetadata"]["HTTPStatusCode"] == status
    assert response["Error"]["Code"] == name
    if message is not None:
        assert response["Error"]["Message"] == message


def start(client, source, **options):
    response = client.start_ingestion_job(**source_key(source), **options)
    assert response["ResponseMetadata"]["HTTPStatusCode"] == 202
    return response["ingestionJob"]


def poll(client, job):
    return client.get_ingestion_job(**job_key(job))["ingestionJob"]


def complete(client, source, **options):
    job = start(client, source, **options)
    assert poll(client, job)["status"] == "IN_PROGRESS"
    completed = poll(client, job)
    assert completed["status"] == "COMPLETE"
    return completed


def test_custom_source_without_connector_specific_fields(client):
    kb = create_kb(client)
    source = client.create_data_source(
        knowledgeBaseId=kb, name="uploaded", dataSourceConfiguration={"type": "CUSTOM"}
    )["dataSource"]
    assert source["dataDeletionPolicy"] == "DELETE"
    assert source["dataSourceConfiguration"] == {"type": "CUSTOM"}
    assert "description" not in source
    assert "vectorIngestionConfiguration" not in source
    assert "serverSideEncryptionConfiguration" not in source


def test_create_source_replay_and_name_conflict(client):
    kb = create_kb(client)
    token = str(uuid4())
    original = create_source(client, kb, clientToken=token)
    assert create_source(client, kb, clientToken=token) == original

    with pytest.raises(ClientError) as exc:
        create_source(client, kb, clientToken=str(uuid4()))
    assert_error(exc, "ConflictException", 409, "Data source manuals already exists")
    assert len(client.list_data_sources(knowledgeBaseId=kb)["dataSourceSummaries"]) == 1

    independent = create_source(client, create_kb(client), clientToken=token)
    assert independent["knowledgeBaseId"] != kb
    assert independent["dataSourceId"] != original["dataSourceId"]


def test_source_update_preserves_identity_and_job_history(client):
    kb = create_kb(client)
    token = str(uuid4())
    old = create_source(
        client,
        kb,
        clientToken=token,
        description="Initial name",
        vectorIngestionConfiguration=CHUNKING,
    )
    job = complete(client, old)
    updated = client.update_data_source(
        **source_key(old),
        name="archive",
        dataSourceConfiguration=S3,
        dataDeletionPolicy="RETAIN",
        vectorIngestionConfiguration=CHUNKING,
        serverSideEncryptionConfiguration=ENCRYPTION,
    )["dataSource"]
    assert updated["name"] == "archive"
    assert updated["dataDeletionPolicy"] == "RETAIN"
    assert updated["serverSideEncryptionConfiguration"] == ENCRYPTION
    assert "description" not in updated
    assert source_key(updated) == source_key(old)
    assert updated["createdAt"] == old["createdAt"]
    assert updated["updatedAt"] >= old["updatedAt"]
    assert client.get_data_source(**source_key(old))["dataSource"] == updated
    assert poll(client, job) == job
    assert create_source(client, kb, clientToken=token) == updated
    assert create_source(client, kb)["dataSourceId"] != old["dataSourceId"]


def test_duplicate_update_leaves_both_sources_intact(client, source):
    other = create_source(client, source["knowledgeBaseId"], name="archive")
    with pytest.raises(ClientError) as exc:
        client.update_data_source(
            **source_key(source), name="archive", dataSourceConfiguration=S3
        )
    assert_error(exc, "ConflictException", 409)
    for item in (source, other):
        assert client.get_data_source(**source_key(item))["dataSource"] == item


@pytest.mark.parametrize(
    "changes",
    [
        {"dataSourceConfiguration": {"type": "CUSTOM"}},
        {"vectorIngestionConfiguration": {}},
        {
            "vectorIngestionConfiguration": {
                "chunkingConfiguration": {"chunkingStrategy": "NONE"}
            }
        },
        {
            "vectorIngestionConfiguration": {
                "chunkingConfiguration": {
                    "chunkingStrategy": "FIXED_SIZE",
                    "fixedSizeChunkingConfiguration": {
                        "maxTokens": 512,
                        "overlapPercentage": 10,
                    },
                }
            }
        },
    ],
)
def test_invalid_source_update_is_atomic(client, changes):
    old = create_source(
        client, create_kb(client), vectorIngestionConfiguration=CHUNKING
    )
    options = {
        "dataSourceConfiguration": S3,
        "vectorIngestionConfiguration": CHUNKING,
        **changes,
    }
    with pytest.raises(ClientError) as exc:
        client.update_data_source(**source_key(old), name="new", **options)
    assert_error(exc, "ValidationException", 400)
    assert client.get_data_source(**source_key(old))["dataSource"] == old


@pytest.mark.parametrize(
    "options",
    [
        {"name": "not valid"},
        {"dataDeletionPolicy": "INVALID"},
        {"dataSourceConfiguration": {"type": "OTHER"}},
        {"dataSourceConfiguration": {"type": "S3"}},
        {"dataSourceConfiguration": {**S3, "type": "CUSTOM"}},
        {"dataSourceConfiguration": {**S3, "type": "WEB"}},
    ],
)
def test_invalid_source_is_not_registered(client, options):
    kb = create_kb(client)
    params = {"name": "manuals", "dataSourceConfiguration": S3, **options}
    with pytest.raises(ClientError) as exc:
        client.create_data_source(knowledgeBaseId=kb, **params)
    assert_error(exc, "ValidationException", 400)
    assert client.list_data_sources(knowledgeBaseId=kb)["dataSourceSummaries"] == []
    assert create_source(client, kb)["name"] == "manuals"


@pytest.mark.parametrize(
    "chunking",
    [
        {"chunkingStrategy": "UNKNOWN"},
        {"chunkingStrategy": "FIXED_SIZE"},
        {**CHUNKING["chunkingConfiguration"], "chunkingStrategy": "NONE"},
        {
            "chunkingStrategy": "FIXED_SIZE",
            "fixedSizeChunkingConfiguration": {
                "maxTokens": 8193,
                "overlapPercentage": 1,
            },
        },
        {
            "chunkingStrategy": "SEMANTIC",
            "semanticChunkingConfiguration": {
                "maxTokens": 512,
                "bufferSize": 2,
                "breakpointPercentileThreshold": 90,
            },
        },
        {
            "chunkingStrategy": "HIERARCHICAL",
            "hierarchicalChunkingConfiguration": {
                "levelConfigurations": [
                    {"maxTokens": 1024},
                    {"maxTokens": 512},
                    {"maxTokens": 128},
                ],
                "overlapTokens": 25,
            },
        },
    ],
)
def test_chunking_strategy_requires_matching_configuration(client, chunking):
    with pytest.raises(ClientError) as exc:
        create_source(
            client,
            create_kb(client),
            vectorIngestionConfiguration={"chunkingConfiguration": chunking},
        )
    assert_error(exc, "ValidationException", 400)


def test_source_pagination_uses_modeled_summaries(client):
    kb = create_kb(client)
    other = create_kb(client)
    sources = []
    for i in range(5):
        sources.append(
            create_source(client, kb, f"source-{i}", description=f"Docs {i}")
        )
        create_source(client, other, f"source-{i}")
    pages = list(
        client.get_paginator("list_data_sources").paginate(
            knowledgeBaseId=kb, PaginationConfig={"PageSize": 2}
        )
    )
    assert [len(p["dataSourceSummaries"]) for p in pages] == [2, 2, 1]
    assert pages[0]["nextToken"] != pages[1]["nextToken"]
    assert "nextToken" not in pages[-1]
    assert [s for page in pages for s in page["dataSourceSummaries"]] == [
        {
            **source_key(item),
            "name": item["name"],
            "description": item["description"],
            "status": "AVAILABLE",
            "updatedAt": item["updatedAt"],
        }
        for item in sources
    ]

    with pytest.raises(ClientError) as exc:
        client.list_data_sources(knowledgeBaseId=other, nextToken=pages[0]["nextToken"])
    assert_error(exc, "ValidationException", 400)


def test_delete_source_releases_name_and_removes_jobs(client, source):
    job = complete(client, source)
    sibling = create_source(client, source["knowledgeBaseId"], "other")
    deleted = client.delete_data_source(**source_key(source))
    assert deleted.pop("ResponseMetadata")["HTTPStatusCode"] == 202
    assert deleted == {**source_key(source), "status": "DELETING"}
    with pytest.raises(ClientError) as exc:
        poll(client, job)
    assert_error(exc, "ResourceNotFoundException", 404)
    with pytest.raises(ClientError) as exc:
        client.delete_data_source(**source_key(source))
    assert_error(exc, "ResourceNotFoundException", 404)
    assert client.get_data_source(**source_key(sibling))["dataSource"] == sibling
    created = create_source(client, source["knowledgeBaseId"])
    assert created["dataSourceId"] != source["dataSourceId"]
    assert (
        client.list_ingestion_jobs(**source_key(created))["ingestionJobSummaries"] == []
    )


def test_delete_knowledge_base_removes_connectors(client, source):
    job = complete(client, source)
    kb = source["knowledgeBaseId"]
    client.delete_knowledge_base(knowledgeBaseId=kb)
    with pytest.raises(ClientError) as exc:
        client.get_data_source(**source_key(source))
    assert_error(
        exc, "ResourceNotFoundException", 404, f"Knowledge base {kb} not found"
    )
    with pytest.raises(ClientError) as exc:
        poll(client, job)
    assert_error(exc, "ResourceNotFoundException", 404)
    with pytest.raises(ClientError) as exc:
        create_source(client, kb)
    assert_error(exc, "ResourceNotFoundException", 404)


def test_source_ids_are_scoped_to_parent_and_region(client, source):
    other_kb = create_kb(client)
    other_region = boto3.client("bedrock-agent", region_name="us-west-2")
    with pytest.raises(ClientError) as exc:
        client.get_data_source(
            knowledgeBaseId=other_kb, dataSourceId=source["dataSourceId"]
        )
    assert_error(exc, "ResourceNotFoundException", 404)
    with pytest.raises(ClientError) as exc:
        other_region.list_data_sources(knowledgeBaseId=source["knowledgeBaseId"])
    assert_error(exc, "ResourceNotFoundException", 404)
    assert client.get_data_source(**source_key(source))["dataSource"] == source


def list_jobs(client, source, **options):
    response = client.list_ingestion_jobs(**source_key(source), **options)
    assert response["ResponseMetadata"]["HTTPStatusCode"] == 200
    return response["ingestionJobSummaries"]


def stop(client, job):
    response = client.stop_ingestion_job(**job_key(job))
    assert response["ResponseMetadata"]["HTTPStatusCode"] == 202
    return response["ingestionJob"]


def test_ingestion_job_lifecycle(client, source):
    assert list_jobs(client, source) == []
    job = start(client, source, description="Import public manuals")
    assert source_key(job) == source_key(source)
    assert re.fullmatch("[a-zA-Z0-9]{10}", job["ingestionJobId"])
    assert job["description"] == "Import public manuals"
    assert job["status"] == "STARTING"
    assert isinstance(job["startedAt"], datetime)
    assert job["updatedAt"] == job["startedAt"]
    assert "clientToken" not in job
    assert list_jobs(client, source) == [job]

    running = poll(client, job)
    assert job_key(running) == job_key(job)
    assert running["status"] == "IN_PROGRESS"
    assert list_jobs(client, source) == [running]

    done = poll(client, job)
    assert done["status"] == "COMPLETE"
    assert done["startedAt"] == running["startedAt"] == job["startedAt"]
    assert done["updatedAt"] >= running["updatedAt"] >= job["updatedAt"]
    assert done["statistics"]["numberOfDocumentsScanned"] == 0
    assert done["statistics"]["numberOfDocumentsFailed"] == 0
    assert not any(done["statistics"].values())
    assert poll(client, done) == done
    assert list_jobs(client, source) == [done]


def test_replay_does_not_advance_job_or_mask_a_new_run(client, source):
    token = str(uuid4())
    job = start(client, source, clientToken=token)
    assert start(client, source, clientToken=token) == job
    running = poll(client, job)
    assert running["status"] == "IN_PROGRESS"
    assert start(client, source, clientToken=token) == running
    done = poll(client, job)
    assert done["status"] == "COMPLETE"

    current = start(client, source)
    assert current["ingestionJobId"] != done["ingestionJobId"]
    assert start(client, source, clientToken=token) == done
    assert list_jobs(client, source) == [done, current]
    with pytest.raises(ClientError) as exc:
        stop(client, done)
    assert_error(exc, "ConflictException", 409)
    assert poll(client, current)["status"] == "IN_PROGRESS"


@pytest.mark.parametrize("in_progress", [True, False])
def test_cancellation_and_conflicts(client, source, in_progress):
    job = start(client, source)
    if in_progress:
        assert poll(client, job)["status"] == "IN_PROGRESS"
    with pytest.raises(ClientError) as exc:
        start(client, source)
    assert_error(exc, "ConflictException", 409)
    with pytest.raises(ClientError) as exc:
        client.update_data_source(
            **source_key(source), name="new-name", dataSourceConfiguration=S3
        )
    assert_error(exc, "ConflictException", 409)
    assert client.get_data_source(**source_key(source))["dataSource"] == source

    stopping = stop(client, job)
    assert stopping["status"] == "STOPPING"
    assert job_key(stopping) == job_key(job)
    assert list_jobs(client, source) == [stopping]
    with pytest.raises(ClientError) as exc:
        stop(client, job)
    assert_error(exc, "ConflictException", 409)
    with pytest.raises(ClientError) as exc:
        client.delete_data_source(**source_key(source))
    assert_error(exc, "ConflictException", 409)
    with pytest.raises(ClientError) as exc:
        start(client, source)
    assert_error(exc, "ConflictException", 409)

    stopped = poll(client, job)
    assert stopped["status"] == "STOPPED"
    assert poll(client, job) == stopped
    following = complete(client, source)
    assert list_jobs(client, source) == [stopped, following]


def test_job_ids_and_tokens_are_scoped_to_the_source(client, source):
    other = create_source(client, source["knowledgeBaseId"], name="private")
    token = str(uuid4())
    first = start(client, source, clientToken=token)
    second = start(client, other, clientToken=token)
    assert first["ingestionJobId"] != second["ingestionJobId"]
    for action in (client.get_ingestion_job, client.stop_ingestion_job):
        with pytest.raises(ClientError) as exc:
            action(**source_key(other), ingestionJobId=first["ingestionJobId"])
        assert_error(exc, "ResourceNotFoundException", 404)

    stop(client, second)
    assert poll(client, second)["status"] == "STOPPED"
    assert list_jobs(client, source) == [first]
    assert poll(client, first)["status"] == "IN_PROGRESS"


def by_status(*statuses):
    return [{"attribute": "STATUS", "operator": "EQ", "values": list(statuses)}]


def test_filter_and_sort_apply_before_pagination(client, source):
    from datetime import timedelta
    from unittest.mock import patch

    # Give the runs distinct start times even on low-resolution clocks.
    base = datetime(2025, 4, 1)
    with patch("moto.bedrockagent.ingestion.utcnow") as now:
        finished = []
        for index in range(4):
            now.return_value = base + timedelta(minutes=index)
            finished.append(complete(client, source, description=f"Run {index}"))
            if index == 1:
                cancelled = start(client, source)
                stop(client, cancelled)
                stopped = poll(client, cancelled)
        now.return_value = base + timedelta(minutes=4)
        current = start(client, source)

    paginator = client.get_paginator("list_ingestion_jobs")
    pages = list(
        paginator.paginate(
            **source_key(source),
            filters=by_status("COMPLETE", "STARTING"),
            sortBy={"attribute": "STARTED_AT", "order": "DESCENDING"},
            PaginationConfig={"PageSize": 2},
        )
    )
    assert len(pages) == 3
    assert "nextToken" in pages[0]
    assert "nextToken" not in pages[-1]
    results = [item for page in pages for item in page["ingestionJobSummaries"]]
    assert results == [current, *reversed(finished)]
    assert list_jobs(client, source, filters=by_status("STOPPED")) == [stopped]
    assert list_jobs(client, source, filters=by_status("FAILED")) == []
    assert list_jobs(
        client, source, sortBy={"attribute": "STATUS", "order": "ASCENDING"}
    ) == [*finished, current, stopped]
    assert poll(client, current)["status"] == "IN_PROGRESS"


def test_unrelated_job_marker_is_rejected(client, source):
    other = create_source(client, source["knowledgeBaseId"], name="private")
    for item in (source, other):
        complete(client, item)
        complete(client, item)
    page = client.list_ingestion_jobs(**source_key(source), maxResults=1)
    with pytest.raises(ClientError) as exc:
        list_jobs(client, other, nextToken=page["nextToken"])
    assert_error(exc, "ValidationException", 400)


@pytest.mark.parametrize(
    "options",
    [
        {"maxResults": 1001},
        {"nextToken": "not-a-token"},
        {"filters": by_status("STARTING") * 2},
        {"filters": by_status(*(["STOPPED"] * 11))},
        {"filters": [{"attribute": "NAME", "operator": "EQ", "values": ["x"]}]},
        {"filters": [{"attribute": "STATUS", "operator": "NE", "values": ["STOPPED"]}]},
        {"sortBy": {"attribute": "DESCRIPTION", "order": "ASCENDING"}},
        {"sortBy": {"attribute": "STATUS", "order": "DESC"}},
    ],
)
def test_invalid_job_list_requests(client, source, options):
    job = start(client, source)
    with pytest.raises(ClientError) as exc:
        list_jobs(client, source, **options)
    assert_error(exc, "ValidationException", 400)
    assert list_jobs(client, source) == [job]


def test_manual_transition_counts_get_requests(client, source):
    model = "bedrockagent::ingestion-job"
    state_manager.set_transition(model, {"progression": "manual", "times": 2})
    try:
        job = start(client, source)
        assert poll(client, job) == job
        assert list_jobs(client, source) == [job]
        assert poll(client, job)["status"] == "IN_PROGRESS"
        stopping = stop(client, job)
        assert poll(client, job) == stopping
        assert poll(client, job)["status"] == "STOPPED"
    finally:
        state_manager.unset_transition(model)


def test_immediate_transition_allows_back_to_back_runs(client, source):
    model = "bedrockagent::ingestion-job"
    state_manager.set_transition(model, {"progression": "immediate"})
    try:
        first = start(client, source)
        second = start(client, source)
        assert first["status"] == second["status"] == "COMPLETE"
        assert list_jobs(client, source) == [first, second]
    finally:
        state_manager.unset_transition(model)
