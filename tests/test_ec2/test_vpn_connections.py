import boto3
import pytest
from botocore.exceptions import ClientError

from moto import mock_aws
from tests.test_ec2 import ec2_aws_verified


@mock_aws
def test_create_vpn_connections():
    client = boto3.client("ec2", region_name="us-east-1")
    customer_gateway_id = client.create_customer_gateway(
        Type="ipsec.1", PublicIp="205.251.242.54", BgpAsn=65534
    )["CustomerGateway"]["CustomerGatewayId"]
    vpn_connection = client.create_vpn_connection(
        Type="ipsec.1",
        VpnGatewayId="vgw-0123abcd",
        CustomerGatewayId=customer_gateway_id,
    )["VpnConnection"]
    assert vpn_connection["VpnConnectionId"].startswith("vpn-")
    assert vpn_connection["Type"] == "ipsec.1"


@pytest.mark.aws_verified
@ec2_aws_verified()
def test_create_vpn_connection_to_both_vpn_gateway_and_transit_gateway(ec2_client=None):
    with pytest.raises(ClientError) as exc:
        ec2_client.create_vpn_connection(
            Type="ipsec.1",
            VpnGatewayId="vgw-0123abcd",
            CustomerGatewayId="cgw-0123abcd",
            TransitGatewayId="gateway_id",
        )
    err = exc.value.response["Error"]
    assert err["Code"] == "InvalidParameterValue"
    assert (
        err["Message"]
        == "The request must not contain both parameter vpnGatewayId and transitGatewayId"
    )


@pytest.mark.aws_verified
@ec2_aws_verified()
def test_create_vpn_connection_to_unknown_customer_gateway(ec2_client=None):
    with pytest.raises(ClientError) as exc:
        ec2_client.create_vpn_connection(
            Type="ipsec.1",
            CustomerGatewayId="cgw-0123abcd",
            TransitGatewayId="gateway_id",
        )
    err = exc.value.response["Error"]
    assert err["Code"] == "InvalidCustomerGatewayID.NotFound"
    assert err["Message"] == "The customerGateway ID 'cgw-0123abcd' does not exist"


@pytest.mark.aws_verified
@ec2_aws_verified()
def test_create_vpn_connection_to_unknown_transit_gateway(ec2_client=None):
    customer_gateway_id = None
    try:
        customer_gateway_id = ec2_client.create_customer_gateway(
            Type="ipsec.1", PublicIp="205.251.242.54", BgpAsn=65534
        )["CustomerGateway"]["CustomerGatewayId"]

        with pytest.raises(ClientError) as exc:
            ec2_client.create_vpn_connection(
                Type="ipsec.1",
                CustomerGatewayId=customer_gateway_id,
                TransitGatewayId="tgw-abcdefghij0123456",
            )
        err = exc.value.response["Error"]
        assert err["Code"] == "InvalidTransitGatewayID.NotFound"
        assert (
            err["Message"]
            == "The transitGateway ID 'tgw-abcdefghij0123456' does not exist"
        )
    finally:
        if customer_gateway_id:
            ec2_client.delete_customer_gateway(CustomerGatewayId=customer_gateway_id)


@mock_aws
def test_delete_vpn_connections():
    client = boto3.client("ec2", region_name="us-east-1")
    customer_gateway_id = client.create_customer_gateway(
        Type="ipsec.1", PublicIp="205.251.242.54", BgpAsn=65534
    )["CustomerGateway"]["CustomerGatewayId"]
    vpn_connection = client.create_vpn_connection(
        Type="ipsec.1",
        VpnGatewayId="vgw-0123abcd",
        CustomerGatewayId=customer_gateway_id,
    )["VpnConnection"]

    conns = retrieve_all_vpncs(client)
    assert vpn_connection["VpnConnectionId"] in [c["VpnConnectionId"] for c in conns]

    client.delete_vpn_connection(VpnConnectionId=vpn_connection["VpnConnectionId"])

    conns = retrieve_all_vpncs(client)
    assert vpn_connection["VpnConnectionId"] in [c["VpnConnectionId"] for c in conns]
    my_cnx = [
        c for c in conns if c["VpnConnectionId"] == vpn_connection["VpnConnectionId"]
    ][0]
    assert my_cnx["State"] == "deleted"


@mock_aws
def test_delete_vpn_connections_bad_id():
    client = boto3.client("ec2", region_name="us-east-1")
    with pytest.raises(ClientError) as ex:
        client.delete_vpn_connection(VpnConnectionId="vpn-0123abcd")
    assert ex.value.response["ResponseMetadata"]["HTTPStatusCode"] == 400
    assert "RequestId" in ex.value.response["ResponseMetadata"]
    assert ex.value.response["Error"]["Code"] == "InvalidVpnConnectionID.NotFound"


@mock_aws
def test_create_vpn_connection_with_vpn_gateway():
    client = boto3.client("ec2", region_name="us-east-1")

    vpn_gateway = client.create_vpn_gateway(Type="ipsec.1").get("VpnGateway", {})
    customer_gateway = client.create_customer_gateway(
        Type="ipsec.1", PublicIp="205.251.242.54", BgpAsn=65534
    ).get("CustomerGateway", {})
    vpn_connection = client.create_vpn_connection(
        Type="ipsec.1",
        VpnGatewayId=vpn_gateway["VpnGatewayId"],
        CustomerGatewayId=customer_gateway["CustomerGatewayId"],
    ).get("VpnConnection", {})

    assert vpn_connection["Type"] == "ipsec.1"
    assert vpn_connection["VpnGatewayId"] == vpn_gateway["VpnGatewayId"]
    assert vpn_connection["CustomerGatewayId"] == customer_gateway["CustomerGatewayId"]


@mock_aws
def test_describe_vpn_connections():
    client = boto3.client("ec2", region_name="us-east-1")

    vpn_gateway = client.create_vpn_gateway(Type="ipsec.1").get("VpnGateway", {})
    customer_gateway = client.create_customer_gateway(
        Type="ipsec.1", PublicIp="205.251.242.54", BgpAsn=65534
    ).get("CustomerGateway", {})
    vpn_connection1 = client.create_vpn_connection(
        Type="ipsec.1",
        VpnGatewayId=vpn_gateway["VpnGatewayId"],
        CustomerGatewayId=customer_gateway["CustomerGatewayId"],
    )["VpnConnection"]
    vpn_connection2 = client.create_vpn_connection(
        Type="ipsec.1",
        VpnGatewayId=vpn_gateway["VpnGatewayId"],
        CustomerGatewayId=customer_gateway["CustomerGatewayId"],
    )["VpnConnection"]

    conns = retrieve_all_vpncs(client)
    assert vpn_connection1["VpnConnectionId"] in [c["VpnConnectionId"] for c in conns]
    assert vpn_connection2["VpnConnectionId"] in [c["VpnConnectionId"] for c in conns]

    conns = client.describe_vpn_connections(
        VpnConnectionIds=[vpn_connection2["VpnConnectionId"]]
    )["VpnConnections"]

    assert conns[0]["VpnConnectionId"] == vpn_connection2["VpnConnectionId"]
    assert conns[0]["VpnGatewayId"] == vpn_gateway["VpnGatewayId"]
    assert conns[0]["Type"] == "ipsec.1"
    assert conns[0]["CustomerGatewayId"] == customer_gateway["CustomerGatewayId"]
    assert conns[0]["State"] == "available"


@mock_aws
def test_describe_vpn_connections_unknown():
    client = boto3.client("ec2", region_name="us-east-1")

    with pytest.raises(ClientError) as ex:
        client.describe_vpn_connections(VpnConnectionIds=["?"])
    err = ex.value.response["Error"]
    assert err["Message"] == "The vpnConnection ID '?' does not exist"
    assert err["Code"] == "InvalidVpnConnectionID.NotFound"


def retrieve_all_vpncs(client, filters=None):
    resp = client.describe_vpn_connections(Filters=filters or [])
    all_vpncs = resp["VpnConnections"]
    token = resp.get("NextToken")
    while token:
        resp = client.describe_vpn_connections(NextToken=token, Filters=filters or [])
        all_vpncs.extend(resp["VpnConnections"])
        token = resp.get("NextToken")
    return all_vpncs


@mock_aws
def test_create_and_delete_vpn_connection_route():
    client = boto3.client("ec2", region_name="us-east-1")
    cgw_id = client.create_customer_gateway(
        Type="ipsec.1", PublicIp="205.251.242.54", BgpAsn=65534
    )["CustomerGateway"]["CustomerGatewayId"]
    vgw_id = client.create_vpn_gateway(Type="ipsec.1")["VpnGateway"]["VpnGatewayId"]
    vpn_id = client.create_vpn_connection(
        Type="ipsec.1",
        CustomerGatewayId=cgw_id,
        VpnGatewayId=vgw_id,
        Options={"StaticRoutesOnly": True},
    )["VpnConnection"]["VpnConnectionId"]

    client.create_vpn_connection_route(
        VpnConnectionId=vpn_id, DestinationCidrBlock="10.1.0.0/16"
    )
    client.create_vpn_connection_route(
        VpnConnectionId=vpn_id, DestinationCidrBlock="10.2.0.0/16"
    )
    # creating the same route twice keeps one entry
    client.create_vpn_connection_route(
        VpnConnectionId=vpn_id, DestinationCidrBlock="10.2.0.0/16"
    )

    conn = client.describe_vpn_connections(VpnConnectionIds=[vpn_id])["VpnConnections"][
        0
    ]
    assert conn["Options"]["StaticRoutesOnly"] is True
    assert conn["Routes"] == [
        {
            "DestinationCidrBlock": "10.1.0.0/16",
            "Source": "Static",
            "State": "available",
        },
        {
            "DestinationCidrBlock": "10.2.0.0/16",
            "Source": "Static",
            "State": "available",
        },
    ]

    client.delete_vpn_connection_route(
        VpnConnectionId=vpn_id, DestinationCidrBlock="10.1.0.0/16"
    )

    conn = client.describe_vpn_connections(VpnConnectionIds=[vpn_id])["VpnConnections"][
        0
    ]
    assert [r["DestinationCidrBlock"] for r in conn["Routes"]] == ["10.2.0.0/16"]


@mock_aws
def test_create_vpn_connection_route_unknown_connection():
    client = boto3.client("ec2", region_name="us-east-1")
    with pytest.raises(ClientError) as exc:
        client.create_vpn_connection_route(
            VpnConnectionId="vpn-0123abcd", DestinationCidrBlock="10.1.0.0/16"
        )
    assert exc.value.response["Error"]["Code"] == "InvalidVpnConnectionID.NotFound"


@mock_aws
def test_describe_vpn_connections_by_route_destination():
    client = boto3.client("ec2", region_name="us-east-1")
    cgw_id = client.create_customer_gateway(
        Type="ipsec.1", PublicIp="205.251.242.54", BgpAsn=65534
    )["CustomerGateway"]["CustomerGatewayId"]
    vgw_id = client.create_vpn_gateway(Type="ipsec.1")["VpnGateway"]["VpnGatewayId"]
    vpn_ids = [
        client.create_vpn_connection(
            Type="ipsec.1", CustomerGatewayId=cgw_id, VpnGatewayId=vgw_id
        )["VpnConnection"]["VpnConnectionId"]
        for _ in range(2)
    ]
    client.create_vpn_connection_route(
        VpnConnectionId=vpn_ids[0], DestinationCidrBlock="10.1.0.0/16"
    )

    conns = client.describe_vpn_connections(
        Filters=[
            {"Name": "route.destination-cidr-block", "Values": ["10.1.0.0/16"]},
            {"Name": "vpn-connection-id", "Values": vpn_ids},
        ]
    )["VpnConnections"]
    assert [c["VpnConnectionId"] for c in conns] == [vpn_ids[0]]


@mock_aws
@pytest.mark.parametrize("static_routes_only", [True, False])
def test_create_vpn_connection_static_routes_only_option(static_routes_only):
    client = boto3.client("ec2", region_name="us-east-1")
    cgw_id = client.create_customer_gateway(
        Type="ipsec.1", PublicIp="205.251.242.54", BgpAsn=65534
    )["CustomerGateway"]["CustomerGatewayId"]
    vgw_id = client.create_vpn_gateway(Type="ipsec.1")["VpnGateway"]["VpnGatewayId"]
    vpn_id = client.create_vpn_connection(
        Type="ipsec.1",
        CustomerGatewayId=cgw_id,
        VpnGatewayId=vgw_id,
        Options={"StaticRoutesOnly": static_routes_only},
    )["VpnConnection"]["VpnConnectionId"]

    conn = client.describe_vpn_connections(VpnConnectionIds=[vpn_id])["VpnConnections"][
        0
    ]
    assert conn["Options"]["StaticRoutesOnly"] is static_routes_only

    filtered = client.describe_vpn_connections(
        Filters=[
            {
                "Name": "option.static-routes-only",
                "Values": [str(static_routes_only).lower()],
            }
        ]
    )["VpnConnections"]
    assert [c["VpnConnectionId"] for c in filtered] == [vpn_id]
