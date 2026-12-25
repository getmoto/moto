"""Unit tests for kafka-supported APIs."""

import boto3
import pytest
from botocore.exceptions import ClientError

from moto import mock_aws

# See our Development Tips on writing tests for hints on how to write good tests:
# http://docs.getmoto.org/en/latest/docs/contributing/development_tips/tests.html


FAKE_TAGS = {"TestKey": "TestValue", "TestKey2": "TestValue2"}


@mock_aws
def test_create_cluster_v2():
    client = boto3.client("kafka", region_name="ap-southeast-1")
    s_cluster_name = "TestServerlessCluster"
    p_cluster_name = "TestProvisionedCluster"

    s_response = client.create_cluster_v2(
        ClusterName=s_cluster_name,
        Serverless={
            "VpcConfigs": [
                {
                    "SubnetIds": ["subnet-0123456789abcdef0"],
                    "SecurityGroupIds": ["sg-0123456789abcdef0"],
                }
            ]
        },
        Tags=FAKE_TAGS,
    )

    p_response = client.create_cluster_v2(
        ClusterName=p_cluster_name,
        Provisioned={
            "BrokerNodeGroupInfo": {
                "InstanceType": "kafka.m5.large",
                "ClientSubnets": ["subnet-0123456789abcdef0"],
                "SecurityGroups": ["sg-0123456789abcdef0"],
            },
            "KafkaVersion": "2.8.1",
            "NumberOfBrokerNodes": 3,
        },
        Tags=FAKE_TAGS,
    )

    assert s_response["ClusterArn"].startswith("arn:aws:kafka")
    assert s_response["ClusterName"] == s_cluster_name
    assert s_response["State"] == "CREATING"

    assert p_response["ClusterArn"].startswith("arn:aws:kafka")
    assert p_response["ClusterName"] == p_cluster_name
    assert p_response["State"] == "CREATING"

    clusters = client.list_clusters_v2()
    assert len(clusters["ClusterInfoList"]) == 2
    assert clusters["ClusterInfoList"][0]["ClusterName"] == s_cluster_name
    assert clusters["ClusterInfoList"][0]["ClusterType"] == "SERVERLESS"
    assert clusters["ClusterInfoList"][1]["ClusterName"] == p_cluster_name
    assert clusters["ClusterInfoList"][1]["ClusterType"] == "PROVISIONED"

    s_resp = client.describe_cluster_v2(ClusterArn=s_response["ClusterArn"])
    s_cluster_info = s_resp["ClusterInfo"]
    p_resp = client.describe_cluster_v2(ClusterArn=p_response["ClusterArn"])
    p_cluster_info = p_resp["ClusterInfo"]

    assert s_cluster_info["ClusterName"] == s_cluster_name
    assert s_cluster_info["State"] == "CREATING"
    assert s_cluster_info["ClusterType"] == "SERVERLESS"
    assert s_cluster_info["Serverless"]["VpcConfigs"][0]["SubnetIds"] == [
        "subnet-0123456789abcdef0"
    ]
    assert s_cluster_info["Serverless"]["VpcConfigs"][0]["SecurityGroupIds"] == [
        "sg-0123456789abcdef0"
    ]
    assert s_cluster_info["Tags"] == FAKE_TAGS

    assert p_cluster_info["ClusterName"] == p_cluster_name
    assert p_cluster_info["State"] == "CREATING"
    assert p_cluster_info["ClusterType"] == "PROVISIONED"
    assert (
        p_cluster_info["Provisioned"]["BrokerNodeGroupInfo"]["InstanceType"]
        == "kafka.m5.large"
    )


@mock_aws
def test_list_tags_for_resource():
    client = boto3.client("kafka", region_name="us-east-2")
    create_resp = client.create_cluster(
        ClusterName="TestCluster",
        BrokerNodeGroupInfo={
            "InstanceType": "kafka.m5.large",
            "ClientSubnets": ["subnet-0123456789abcdef0"],
            "SecurityGroups": ["sg-0123456789abcdef0"],
        },
        KafkaVersion="2.8.1",
        NumberOfBrokerNodes=3,
        Tags=FAKE_TAGS,
    )

    TempTags = {"TestKey3": "TestValue3"}

    client.tag_resource(
        ResourceArn=create_resp["ClusterArn"],
        Tags=TempTags,
    )

    tags = client.list_tags_for_resource(ResourceArn=create_resp["ClusterArn"])
    assert tags["Tags"] == {**FAKE_TAGS, **TempTags}

    client.untag_resource(
        ResourceArn=create_resp["ClusterArn"],
        TagKeys=["TestKey3"],
    )

    tags = client.list_tags_for_resource(ResourceArn=create_resp["ClusterArn"])

    assert tags["Tags"] == FAKE_TAGS


@mock_aws
def test_create_cluster():
    client = boto3.client("kafka", region_name="eu-west-1")
    cluster_name = "TestCluster"
    response = client.create_cluster(
        ClusterName=cluster_name,
        BrokerNodeGroupInfo={
            "InstanceType": "kafka.m5.large",
            "ClientSubnets": ["subnet-0123456789abcdef0"],
            "SecurityGroups": ["sg-0123456789abcdef0"],
        },
        KafkaVersion="2.8.1",
        NumberOfBrokerNodes=3,
        Tags=FAKE_TAGS,
    )

    assert response["ClusterArn"].startswith("arn:aws:kafka")
    assert response["ClusterName"] == cluster_name
    assert response["State"] == "CREATING"

    clusters = client.list_clusters()
    assert len(clusters["ClusterInfoList"]) == 1
    assert clusters["ClusterInfoList"][0]["ClusterName"] == cluster_name

    resp = client.describe_cluster(ClusterArn=response["ClusterArn"])
    assert resp["ClusterInfo"]["ClusterName"] == cluster_name
    assert resp["ClusterInfo"]["State"] == "CREATING"
    assert resp["ClusterInfo"]["CurrentBrokerSoftwareInfo"]["KafkaVersion"] == "2.8.1"
    assert resp["ClusterInfo"]["NumberOfBrokerNodes"] == 3
    assert (
        resp["ClusterInfo"]["BrokerNodeGroupInfo"]["InstanceType"] == "kafka.m5.large"
    )
    assert resp["ClusterInfo"]["BrokerNodeGroupInfo"]["ClientSubnets"] == [
        "subnet-0123456789abcdef0"
    ]
    assert resp["ClusterInfo"]["BrokerNodeGroupInfo"]["SecurityGroups"] == [
        "sg-0123456789abcdef0"
    ]
    assert resp["ClusterInfo"]["Tags"] == FAKE_TAGS


@mock_aws
def test_delete_cluster():
    client = boto3.client("kafka", region_name="us-east-2")
    create_resp = client.create_cluster(
        ClusterName="TestCluster",
        BrokerNodeGroupInfo={
            "InstanceType": "kafka.m5.large",
            "ClientSubnets": ["subnet-0123456789abcdef0"],
            "SecurityGroups": ["sg-0123456789abcdef0"],
        },
        KafkaVersion="2.8.1",
        NumberOfBrokerNodes=3,
        Tags=FAKE_TAGS,
    )

    client.delete_cluster(ClusterArn=create_resp["ClusterArn"])
    clusters = client.list_clusters()
    assert len(clusters["ClusterInfoList"]) == 0


@mock_aws
def test_list_clusters_v2():
    client = boto3.client("kafka", region_name="ap-southeast-1")
    s_cluster_name = "TestServerlessCluster"
    p_cluster_name = "TestProvisionedCluster"

    client.create_cluster_v2(
        ClusterName=s_cluster_name,
        Serverless={
            "VpcConfigs": [
                {
                    "SubnetIds": ["subnet-0123456789abcdef0"],
                    "SecurityGroupIds": ["sg-0123456789abcdef0"],
                }
            ]
        },
        Tags=FAKE_TAGS,
    )

    client.create_cluster_v2(
        ClusterName=p_cluster_name,
        Provisioned={
            "BrokerNodeGroupInfo": {
                "InstanceType": "kafka.m5.large",
                "ClientSubnets": ["subnet-0123456789abcdef0"],
                "SecurityGroups": ["sg-0123456789abcdef0"],
            },
            "KafkaVersion": "2.8.1",
            "NumberOfBrokerNodes": 3,
        },
        Tags=FAKE_TAGS,
    )

    clusters = client.list_clusters_v2()

    assert len(clusters["ClusterInfoList"]) == 2
    for cluster in clusters["ClusterInfoList"]:
        assert "ActiveOperationArn" in cluster
        assert "ClusterType" in cluster
        assert "ClusterArn" in cluster
        assert "ClusterName" in cluster
        assert "CreationTime" in cluster
        assert "CurrentVersion" in cluster
        assert "State" in cluster
        assert "StateInfo" in cluster
        assert "Tags" in cluster

        cluster_type = cluster["ClusterType"]
        assert cluster_type[0].upper() + cluster_type[1:].lower() in cluster


@mock_aws
def test_put_cluster_policy():
    client = boto3.client("kafka", region_name="us-east-2")
    create_resp = client.create_cluster(
        ClusterName="TestCluster",
        BrokerNodeGroupInfo={
            "InstanceType": "kafka.m5.large",
            "ClientSubnets": ["subnet-0123456789abcdef0"],
            "SecurityGroups": ["sg-0123456789abcdef0"],
        },
        KafkaVersion="2.8.1",
        NumberOfBrokerNodes=3,
        Tags=FAKE_TAGS,
    )

    cluster_arn = create_resp["ClusterArn"]

    policy_doc = """
        {
            "Version":"2012-10-17",
            "Statement":[
                {"Effect":"Allow",
                "Principal":"*",
                "Action":"kafka:*",
                "Resource":"*"}
                ]
            }

    """

    put_resp = client.put_cluster_policy(
        ClusterArn=cluster_arn,
        CurrentVersion="",
        Policy=policy_doc,
    )

    assert "CurrentVersion" in put_resp
    first_version = put_resp["CurrentVersion"]
    assert first_version != ""

    # Verify get_cluser_policy
    get_resp = client.get_cluster_policy(ClusterArn=cluster_arn)
    assert get_resp["Policy"] == policy_doc
    assert get_resp["CurrentVersion"] == first_version

    # Update policy
    updated_policy_doc = """
        {
            "Version":"2012-10-17",
            "Statement":[
                {"Effect":"Allow",
                "Principal":"*",
                "Action":"kafka:*",
                "Resource":"*"}
                ]
            }

    """

    put_resp2 = client.put_cluster_policy(
        ClusterArn=cluster_arn,
        CurrentVersion=first_version,
        Policy=updated_policy_doc,
    )
    second_version = put_resp2["CurrentVersion"]
    assert second_version != first_version  # version should update

    # get updated policy
    get_resp2 = client.get_cluster_policy(ClusterArn=cluster_arn)
    assert get_resp2["Policy"] == updated_policy_doc
    assert get_resp2["CurrentVersion"] == second_version

    # update old version. Should raise error
    with pytest.raises(ClientError) as exc:
        client.put_cluster_policy(
            ClusterArn=cluster_arn,
            CurrentVersion=first_version,
            Policy=policy_doc,
        )
    resp = exc.value.response
    error = resp["Error"]
    metadata = resp["ResponseMetadata"]
    assert metadata["HTTPStatusCode"] == 400
    assert error["Code"] == "BadRequestException"
    assert (
        error["Message"]
        == f"Version mismatch: expected {second_version}, got {first_version}"
    )


@mock_aws
def test_put_cluster_policy_not_found():
    client = boto3.client("kafka", region_name="us-east-2")
    with pytest.raises(ClientError) as exc:
        client.put_cluster_policy(
            ClusterArn="INVALID_ARN",
            CurrentVersion="",
            Policy="",
        )
    resp = exc.value.response
    error = resp["Error"]
    metadata = resp["ResponseMetadata"]
    assert metadata["HTTPStatusCode"] == 400
    assert error["Code"] == "BadRequestException"
    assert error["Message"] == "Resource not found: INVALID_ARN"


@mock_aws
def test_get_cluster_policy_not_found():
    client = boto3.client("kafka", region_name="us-east-2")
    with pytest.raises(ClientError) as exc:
        client.get_cluster_policy(ClusterArn="INVALID_ARN")
    resp = exc.value.response
    error = resp["Error"]
    metadata = resp["ResponseMetadata"]
    assert metadata["HTTPStatusCode"] == 400
    assert error["Code"] == "NotFoundException"
    assert error["Message"] == "Resource not found: INVALID_ARN"


@mock_aws
def test_delete_cluster_policy():
    client = boto3.client("kafka", region_name="us-east-2")
    create_resp = client.create_cluster(
        ClusterName="TestCluster",
        BrokerNodeGroupInfo={
            "InstanceType": "kafka.m5.large",
            "ClientSubnets": ["subnet-0123456789abcdef0"],
            "SecurityGroups": ["sg-0123456789abcdef0"],
        },
        KafkaVersion="2.8.1",
        NumberOfBrokerNodes=3,
        Tags=FAKE_TAGS,
    )
    cluster_arn = create_resp["ClusterArn"]

    policy_doc = '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":"*","Action":"kafka:*","Resource":"*"}]}'
    client.put_cluster_policy(
        ClusterArn=cluster_arn,
        CurrentVersion="",
        Policy=policy_doc,
    )

    get_resp = client.get_cluster_policy(ClusterArn=cluster_arn)
    assert get_resp["Policy"] == policy_doc

    delete_resp = client.delete_cluster_policy(ClusterArn=cluster_arn)
    assert delete_resp["ResponseMetadata"]["HTTPStatusCode"] == 200

    get_resp = client.get_cluster_policy(ClusterArn=cluster_arn)
    assert get_resp["Policy"] == ""
    assert get_resp["CurrentVersion"] == ""


@mock_aws
def test_delete_cluster_policy_not_found():
    client = boto3.client("kafka", region_name="us-east-2")
    with pytest.raises(ClientError) as exc:
        client.delete_cluster_policy(ClusterArn="INVALID_ARN")
    resp = exc.value.response
    error = resp["Error"]
    metadata = resp["ResponseMetadata"]
    assert metadata["HTTPStatusCode"] == 400
    assert error["Code"] == "NotFoundException"
    assert error["Message"] == "Resource not found: INVALID_ARN"


def _create_serverless_cluster(client, name):
    return client.create_cluster_v2(
        ClusterName=name,
        Serverless={
            "VpcConfigs": [
                {
                    "SubnetIds": ["subnet-0123456789abcdef0"],
                    "SecurityGroupIds": ["sg-0123456789abcdef0"],
                }
            ]
        },
    )


def _create_provisioned_cluster(client, name):
    return client.create_cluster_v2(
        ClusterName=name,
        Provisioned={
            "BrokerNodeGroupInfo": {
                "InstanceType": "kafka.m5.large",
                "ClientSubnets": ["subnet-0123456789abcdef0"],
                "SecurityGroups": ["sg-0123456789abcdef0"],
            },
            "KafkaVersion": "2.8.1",
            "NumberOfBrokerNodes": 3,
        },
    )


@mock_aws
def test_list_clusters_v2_applies_the_cluster_name_filter():
    client = boto3.client("kafka", region_name="eu-west-1")
    _create_serverless_cluster(client, "analytics-stream")
    _create_provisioned_cluster(client, "analytics-batch")
    _create_provisioned_cluster(client, "billing")

    clusters = client.list_clusters_v2(ClusterNameFilter="analytics")

    names = sorted(c["ClusterName"] for c in clusters["ClusterInfoList"])
    assert names == ["analytics-batch", "analytics-stream"]


@mock_aws
def test_list_clusters_v2_matches_the_name_filter_at_the_start_only():
    client = boto3.client("kafka", region_name="eu-west-1")
    _create_provisioned_cluster(client, "prod-events")
    _create_provisioned_cluster(client, "events-prod")

    clusters = client.list_clusters_v2(ClusterNameFilter="events")

    names = [c["ClusterName"] for c in clusters["ClusterInfoList"]]
    assert names == ["events-prod"]


@mock_aws
def test_list_clusters_v2_applies_the_cluster_type_filter():
    client = boto3.client("kafka", region_name="eu-west-1")
    _create_serverless_cluster(client, "stream")
    _create_provisioned_cluster(client, "batch")

    serverless = client.list_clusters_v2(ClusterTypeFilter="SERVERLESS")
    provisioned = client.list_clusters_v2(ClusterTypeFilter="PROVISIONED")
    every = client.list_clusters_v2(ClusterTypeFilter="ALL")

    assert [c["ClusterName"] for c in serverless["ClusterInfoList"]] == ["stream"]
    assert [c["ClusterName"] for c in provisioned["ClusterInfoList"]] == ["batch"]
    assert len(every["ClusterInfoList"]) == 2


@mock_aws
def test_list_clusters_v2_combines_both_filters():
    client = boto3.client("kafka", region_name="eu-west-1")
    _create_serverless_cluster(client, "analytics-stream")
    _create_provisioned_cluster(client, "analytics-batch")
    _create_serverless_cluster(client, "billing-stream")

    clusters = client.list_clusters_v2(
        ClusterNameFilter="analytics", ClusterTypeFilter="SERVERLESS"
    )

    assert [c["ClusterName"] for c in clusters["ClusterInfoList"]] == [
        "analytics-stream"
    ]


@mock_aws
def test_list_clusters_applies_the_cluster_name_filter():
    client = boto3.client("kafka", region_name="eu-west-1")
    _create_provisioned_cluster(client, "analytics-batch")
    _create_provisioned_cluster(client, "billing")

    clusters = client.list_clusters(ClusterNameFilter="analytics")

    assert [c["ClusterName"] for c in clusters["ClusterInfoList"]] == [
        "analytics-batch"
    ]


@mock_aws
def test_list_clusters_without_a_filter_returns_everything():
    client = boto3.client("kafka", region_name="eu-west-1")
    _create_provisioned_cluster(client, "analytics-batch")
    _create_provisioned_cluster(client, "billing")

    clusters = client.list_clusters()

    assert len(clusters["ClusterInfoList"]) == 2


def _create_cluster_with(client, name="Events", brokers=3, **settings):
    return client.create_cluster_v2(
        ClusterName=name,
        Provisioned={
            "BrokerNodeGroupInfo": {
                "InstanceType": "kafka.m5.large",
                "ClientSubnets": ["subnet-0123456789abcdef0"],
            },
            "KafkaVersion": "3.6.0",
            "NumberOfBrokerNodes": brokers,
            **settings,
        },
    )["ClusterArn"]


def _ports(response):
    """Map each connection string to the ports it uses."""
    return {
        key: {int(broker.rsplit(":", 1)[1]) for broker in value.split(",")}
        for key, value in response.items()
        if key != "ResponseMetadata"
    }


@mock_aws
def test_get_bootstrap_brokers_defaults_to_tls():
    client = boto3.client("kafka", region_name="eu-west-1")
    arn = _create_cluster_with(client, brokers=2)

    resp = client.get_bootstrap_brokers(ClusterArn=arn)

    assert _ports(resp) == {"BootstrapBrokerStringTls": {9094}}
    hosts = resp["BootstrapBrokerStringTls"].split(",")
    assert len(hosts) == 2
    assert hosts[0].startswith("b-1.events.")
    assert hosts[1].startswith("b-2.events.")
    assert hosts[0].endswith(".kafka.eu-west-1.amazonaws.com:9094")
    # The same cluster always returns the same brokers
    again = client.get_bootstrap_brokers(ClusterArn=arn)
    assert again["BootstrapBrokerStringTls"] == resp["BootstrapBrokerStringTls"]


@pytest.mark.parametrize(
    "client_broker,expected",
    [
        ("TLS", {"BootstrapBrokerStringTls": {9094}}),
        ("PLAINTEXT", {"BootstrapBrokerString": {9092}}),
        (
            "TLS_PLAINTEXT",
            {"BootstrapBrokerString": {9092}, "BootstrapBrokerStringTls": {9094}},
        ),
    ],
)
@mock_aws
def test_get_bootstrap_brokers_follows_encryption_in_transit(client_broker, expected):
    client = boto3.client("kafka", region_name="eu-west-1")
    arn = _create_cluster_with(
        client,
        EncryptionInfo={"EncryptionInTransit": {"ClientBroker": client_broker}},
    )

    assert _ports(client.get_bootstrap_brokers(ClusterArn=arn)) == expected


@pytest.mark.parametrize(
    "authentication,expected",
    [
        (
            {"Sasl": {"Iam": {"Enabled": True}}},
            {"BootstrapBrokerStringSaslIam": {9098}},
        ),
        (
            {"Sasl": {"Scram": {"Enabled": True}, "Iam": {"Enabled": False}}},
            {"BootstrapBrokerStringSaslScram": {9096}},
        ),
        (
            {"Tls": {"Enabled": True, "CertificateAuthorityArnList": []}},
            {"BootstrapBrokerStringTls": {9094}},
        ),
        (
            {
                "Sasl": {"Iam": {"Enabled": True}},
                "Unauthenticated": {"Enabled": True},
            },
            {
                "BootstrapBrokerStringSaslIam": {9098},
                "BootstrapBrokerStringTls": {9094},
            },
        ),
    ],
)
@mock_aws
def test_get_bootstrap_brokers_follows_client_authentication(authentication, expected):
    client = boto3.client("kafka", region_name="eu-west-1")
    arn = _create_cluster_with(client, ClientAuthentication=authentication)

    assert _ports(client.get_bootstrap_brokers(ClusterArn=arn)) == expected


@mock_aws
def test_get_bootstrap_brokers_returns_three_brokers_at_most():
    client = boto3.client("kafka", region_name="eu-west-1")
    arn = _create_cluster_with(client, brokers=6)

    resp = client.get_bootstrap_brokers(ClusterArn=arn)

    assert len(resp["BootstrapBrokerStringTls"].split(",")) == 3


@mock_aws
def test_get_bootstrap_brokers_for_a_cluster_created_with_v1():
    client = boto3.client("kafka", region_name="eu-west-1")
    arn = client.create_cluster(
        ClusterName="legacy",
        BrokerNodeGroupInfo={
            "InstanceType": "kafka.m5.large",
            "ClientSubnets": ["subnet-0123456789abcdef0"],
        },
        KafkaVersion="3.6.0",
        NumberOfBrokerNodes=3,
        ClientAuthentication={"Sasl": {"Scram": {"Enabled": True}}},
    )["ClusterArn"]

    resp = client.get_bootstrap_brokers(ClusterArn=arn)

    assert _ports(resp) == {"BootstrapBrokerStringSaslScram": {9096}}


@mock_aws
def test_get_bootstrap_brokers_serverless():
    client = boto3.client("kafka", region_name="eu-west-1")
    arn = _create_serverless_cluster(client, "stream")["ClusterArn"]

    resp = client.get_bootstrap_brokers(ClusterArn=arn)

    assert _ports(resp) == {"BootstrapBrokerStringSaslIam": {9098}}
    assert ".kafka-serverless.eu-west-1." in resp["BootstrapBrokerStringSaslIam"]


@mock_aws
def test_get_bootstrap_brokers_unknown_cluster():
    client = boto3.client("kafka", region_name="eu-west-1")
    with pytest.raises(ClientError) as exc:
        client.get_bootstrap_brokers(ClusterArn="INVALID_ARN")
    assert exc.value.response["Error"]["Code"] == "BadRequestException"


@mock_aws
def test_create_cluster_v2_keeps_the_provisioned_settings():
    client = boto3.client("kafka", region_name="eu-west-1")
    settings = {
        "ClientAuthentication": {"Sasl": {"Iam": {"Enabled": True}}},
        "EncryptionInfo": {
            "EncryptionInTransit": {"ClientBroker": "TLS", "InCluster": True}
        },
        "EnhancedMonitoring": "PER_BROKER",
        "LoggingInfo": {
            "BrokerLogs": {"CloudWatchLogs": {"Enabled": True, "LogGroup": "msk"}}
        },
        "OpenMonitoring": {
            "Prometheus": {"JmxExporter": {"EnabledInBroker": True}},
        },
    }
    configuration = {
        "Arn": "arn:aws:kafka:eu-west-1:123456789012:configuration/c/1",
        "Revision": 2,
    }
    arn = _create_cluster_with(client, ConfigurationInfo=configuration, **settings)

    cluster = client.describe_cluster_v2(ClusterArn=arn)["ClusterInfo"]["Provisioned"]

    assert {key: cluster[key] for key in settings} == settings
    software = cluster["CurrentBrokerSoftwareInfo"]
    assert software["ConfigurationArn"] == configuration["Arn"]
    assert software["ConfigurationRevision"] == configuration["Revision"]
