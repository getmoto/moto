from moto.core.responses import ActionResult, BaseResponse, EmptyResult

from .models import ManagedBlockchainBackend, managedblockchain_backends


class ManagedBlockchainResponse(BaseResponse):
    def __init__(self) -> None:
        super().__init__(service_name="managedblockchain")
        self.automated_parameter_parsing = True

    @property
    def backend(self) -> ManagedBlockchainBackend:
        return managedblockchain_backends[self.current_account][self.region]

    def list_networks(self) -> ActionResult:
        networks = self.backend.list_networks()
        return ActionResult({"Networks": networks})

    def create_network(self) -> ActionResult:
        response = self.backend.create_network(
            name=self._get_param("Name"),
            framework=self._get_param("Framework"),
            frameworkversion=self._get_param("FrameworkVersion"),
            frameworkconfiguration=self._get_param("FrameworkConfiguration"),
            voting_policy=self._get_param("VotingPolicy"),
            member_configuration=self._get_param("MemberConfiguration"),
            description=self._get_param("Description"),
        )
        return ActionResult(response)

    def get_network(self) -> ActionResult:
        network_id = self._get_param("NetworkId")
        network = self.backend.get_network(network_id)
        return ActionResult({"Network": network})

    def list_proposals(self) -> ActionResult:
        network_id = self._get_param("NetworkId")
        proposals = self.backend.list_proposals(network_id)
        return ActionResult({"Proposals": proposals})

    def create_proposal(self) -> ActionResult:
        response = self.backend.create_proposal(
            networkid=self._get_param("NetworkId"),
            memberid=self._get_param("MemberId"),
            actions=self._get_param("Actions"),
            description=self._get_param("Description"),
        )
        return ActionResult(response)

    def get_proposal(self) -> ActionResult:
        network_id = self._get_param("NetworkId")
        proposal_id = self._get_param("ProposalId")
        proposal = self.backend.get_proposal(network_id, proposal_id)
        return ActionResult({"Proposal": proposal})

    def list_proposal_votes(self) -> ActionResult:
        network_id = self._get_param("NetworkId")
        proposal_id = self._get_param("ProposalId")
        votes = self.backend.list_proposal_votes(network_id, proposal_id)
        return ActionResult({"ProposalVotes": votes})

    def vote_on_proposal(self) -> ActionResult:
        self.backend.vote_on_proposal(
            networkid=self._get_param("NetworkId"),
            proposalid=self._get_param("ProposalId"),
            votermemberid=self._get_param("VoterMemberId"),
            vote=self._get_param("Vote"),
        )
        return EmptyResult()

    def list_invitations(self) -> ActionResult:
        invitations = self.backend.list_invitations()
        return ActionResult({"Invitations": invitations})

    def reject_invitation(self) -> ActionResult:
        invitation_id = self._get_param("InvitationId")
        self.backend.reject_invitation(invitation_id)
        return EmptyResult()

    def list_members(self) -> ActionResult:
        network_id = self._get_param("NetworkId")
        members = self.backend.list_members(network_id)
        return ActionResult({"Members": members})

    def create_member(self) -> ActionResult:
        response = self.backend.create_member(
            invitationid=self._get_param("InvitationId"),
            networkid=self._get_param("NetworkId"),
            member_configuration=self._get_param("MemberConfiguration"),
        )
        return ActionResult(response)

    def get_member(self) -> ActionResult:
        network_id = self._get_param("NetworkId")
        member_id = self._get_param("MemberId")
        member = self.backend.get_member(network_id, member_id)
        return ActionResult({"Member": member})

    def update_member(self) -> ActionResult:
        self.backend.update_member(
            networkid=self._get_param("NetworkId"),
            memberid=self._get_param("MemberId"),
            logpublishingconfiguration=self._get_param("LogPublishingConfiguration"),
        )
        return EmptyResult()

    def delete_member(self) -> ActionResult:
        network_id = self._get_param("NetworkId")
        member_id = self._get_param("MemberId")
        self.backend.delete_member(network_id, member_id)
        return EmptyResult()

    def list_nodes(self) -> ActionResult:
        nodes = self.backend.list_nodes(
            networkid=self._get_param("NetworkId"),
            memberid=self._get_param("MemberId"),
            status=self._get_param("Status"),
        )
        return ActionResult({"Nodes": nodes})

    def create_node(self) -> ActionResult:
        node_configuration = self._get_param("NodeConfiguration")
        response = self.backend.create_node(
            networkid=self._get_param("NetworkId"),
            memberid=self._get_param("MemberId"),
            availabilityzone=node_configuration["AvailabilityZone"],
            instancetype=node_configuration["InstanceType"],
            logpublishingconfiguration=node_configuration["LogPublishingConfiguration"],
            state_db=node_configuration.get("StateDB"),
        )
        return ActionResult(response)

    def get_node(self) -> ActionResult:
        node = self.backend.get_node(
            networkid=self._get_param("NetworkId"),
            memberid=self._get_param("MemberId"),
            nodeid=self._get_param("NodeId"),
        )
        return ActionResult({"Node": node})

    def update_node(self) -> ActionResult:
        self.backend.update_node(
            networkid=self._get_param("NetworkId"),
            memberid=self._get_param("MemberId"),
            nodeid=self._get_param("NodeId"),
            logpublishingconfiguration=self._get_param("LogPublishingConfiguration"),
        )
        return EmptyResult()

    def delete_node(self) -> ActionResult:
        self.backend.delete_node(
            networkid=self._get_param("NetworkId"),
            memberid=self._get_param("MemberId"),
            nodeid=self._get_param("NodeId"),
        )
        return EmptyResult()
