import re
import string
from typing import Any

from moto.moto_api._internal import mock_random as random


def get_network_id() -> str:
    return "n-" + "".join(
        random.choice(string.ascii_uppercase + string.digits) for _ in range(26)
    )


def get_member_id() -> str:
    return "m-" + "".join(
        random.choice(string.ascii_uppercase + string.digits) for _ in range(26)
    )


def get_proposal_id() -> str:
    return "p-" + "".join(
        random.choice(string.ascii_uppercase + string.digits) for _ in range(26)
    )


def get_invitation_id() -> str:
    return "in-" + "".join(
        random.choice(string.ascii_uppercase + string.digits) for _ in range(26)
    )


def member_name_exist_in_network(
    members: dict[str, Any], networkid: str, membername: str
) -> bool:
    for member in members.values():
        if member.network_id == networkid:
            if member.name == membername:
                return True
    return False


def number_of_members_in_network(
    members: dict[str, Any], networkid: str, member_status: str | None = None
) -> int:
    return len(
        [
            member
            for member in members.values()
            if member.network_id == networkid
            and (member_status is None or member.member_status == member_status)
        ]
    )


def admin_password_ok(password: str) -> bool:
    if not re.search("[a-z]", password):
        return False
    elif not re.search("[A-Z]", password):
        return False
    elif not re.search("[0-9]", password):
        return False
    elif re.search("['\"@\\/]", password):
        return False
    else:
        return True


def get_node_id() -> str:
    return "nd-" + "".join(
        random.choice(string.ascii_uppercase + string.digits) for _ in range(26)
    )


def number_of_nodes_in_member(
    nodes: dict[str, Any], memberid: str, node_status: str | None = None
) -> int:
    return len(
        [
            node
            for node in nodes.values()
            if node.member_id == memberid
            and (node_status is None or node.node_status == node_status)
        ]
    )


def nodes_in_member(nodes: dict[str, Any], memberid: str) -> list[str]:
    return [nodid for nodid in nodes if nodes[nodid].member_id == memberid]
