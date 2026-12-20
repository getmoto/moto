from typing import Any

from moto.core.responses import ActionResult, BaseResponse, EmptyResult

from .models import (
    FakeAccount,
    FakeOrganization,
    FakeOrganizationalUnit,
    FakePolicy,
    FakeRoot,
    OrganizationsBackend,
    organizations_backends,
)


def _organization(org: FakeOrganization) -> dict[str, Any]:
    return {
        "Id": org.id,
        "Arn": org.arn,
        "FeatureSet": org.feature_set,
        "MasterAccountArn": org.master_account_arn,
        "MasterAccountId": org.master_account_id,
        "MasterAccountEmail": org.master_account_email,
        "AvailablePolicyTypes": org.available_policy_types,
    }


def _root(root: FakeRoot) -> dict[str, Any]:
    return {
        "Id": root.id,
        "Arn": root.arn,
        "Name": root.name,
        "PolicyTypes": root.policy_types,
    }


def _organizational_unit(ou: FakeOrganizationalUnit) -> dict[str, Any]:
    return {"Id": ou.id, "Arn": ou.arn, "Name": ou.name}


def _account(account: FakeAccount) -> dict[str, Any]:
    return {
        "Id": account.id,
        "Arn": account.arn,
        "Email": account.email,
        "Name": account.name,
        "Status": account.status,
        "State": account.state,
        "JoinedMethod": account.joined_method,
        "JoinedTimestamp": account.create_time,
    }


def _create_account_status(account: FakeAccount) -> dict[str, Any]:
    return {
        "Id": account.create_account_status_id,
        "AccountName": account.name,
        "State": account.create_account_state,
        "RequestedTimestamp": account.create_time,
        "CompletedTimestamp": account.create_time,
        "AccountId": account.id,
    }


def _policy_summary(policy: FakePolicy) -> dict[str, Any]:
    return {
        "Id": policy.id,
        "Arn": policy.arn,
        "Name": policy.name,
        "Description": policy.description,
        "Type": policy.type,
        "AwsManaged": policy.aws_managed,
    }


def _policy(policy: FakePolicy) -> dict[str, Any]:
    return {"PolicySummary": _policy_summary(policy), "Content": policy.content}


class OrganizationsResponse(BaseResponse):
    def __init__(self) -> None:
        super().__init__(service_name="organizations")
        self.automated_parameter_parsing = True

    @property
    def organizations_backend(self) -> OrganizationsBackend:
        return organizations_backends[self.current_account][self.partition]

    def create_organization(self) -> ActionResult:
        org = self.organizations_backend.create_organization(
            region=self.region, feature_set=self._get_param("FeatureSet")
        )
        return ActionResult({"Organization": _organization(org)})

    def describe_organization(self) -> ActionResult:
        org = self.organizations_backend.describe_organization()
        return ActionResult({"Organization": _organization(org)})

    def delete_organization(self) -> ActionResult:
        self.organizations_backend.delete_organization()
        return EmptyResult()

    def list_roots(self) -> ActionResult:
        roots = self.organizations_backend.list_roots()
        return ActionResult({"Roots": [_root(root) for root in roots]})

    def create_organizational_unit(self) -> ActionResult:
        ou = self.organizations_backend.create_organizational_unit(
            parent_id=self._get_param("ParentId"),
            name=self._get_param("Name"),
            tags=self._get_param("Tags"),
        )
        return ActionResult({"OrganizationalUnit": _organizational_unit(ou)})

    def delete_organizational_unit(self) -> ActionResult:
        self.organizations_backend.delete_organizational_unit(
            organizational_unit_id=self._get_param("OrganizationalUnitId")
        )
        return EmptyResult()

    def update_organizational_unit(self) -> ActionResult:
        ou = self.organizations_backend.update_organizational_unit(
            organizational_unit_id=self._get_param("OrganizationalUnitId"),
            name=self._get_param("Name"),
        )
        return ActionResult({"OrganizationalUnit": _organizational_unit(ou)})

    def describe_organizational_unit(self) -> ActionResult:
        ou = self.organizations_backend.describe_organizational_unit(
            organizational_unit_id=self._get_param("OrganizationalUnitId")
        )
        return ActionResult({"OrganizationalUnit": _organizational_unit(ou)})

    def list_organizational_units_for_parent(self) -> ActionResult:
        max_results = self._get_int_param("MaxResults")
        next_token = self._get_param("NextToken")
        parent_id = self._get_param("ParentId")
        (
            ous,
            next_token,
        ) = self.organizations_backend.list_organizational_units_for_parent(
            max_results=max_results, next_token=next_token, parent_id=parent_id
        )
        result = {
            "OrganizationalUnits": [_organizational_unit(ou) for ou in ous],
            "NextToken": next_token,
        }
        return ActionResult(result)

    def list_parents(self) -> ActionResult:
        parents = self.organizations_backend.list_parents(
            child_id=self._get_param("ChildId")
        )
        result = {"Parents": [{"Id": ou.id, "Type": ou.type} for ou in parents]}
        return ActionResult(result)

    def create_account(self) -> ActionResult:
        account = self.organizations_backend.create_account(
            account_name=self._get_param("AccountName"),
            email=self._get_param("Email"),
            role_name=self._get_param("RoleName"),
            tags=self._get_param("Tags"),
        )
        return ActionResult({"CreateAccountStatus": _create_account_status(account)})

    def close_account(self) -> ActionResult:
        self.organizations_backend.close_account(
            account_id=self._get_param("AccountId")
        )
        return EmptyResult()

    def describe_account(self) -> ActionResult:
        account = self.organizations_backend.describe_account(
            account_id=self._get_param("AccountId")
        )
        return ActionResult({"Account": _account(account)})

    def describe_create_account_status(self) -> ActionResult:
        account = self.organizations_backend.describe_create_account_status(
            create_account_request_id=self._get_param("CreateAccountRequestId")
        )
        return ActionResult({"CreateAccountStatus": _create_account_status(account)})

    def list_create_account_status(self) -> ActionResult:
        accounts, next_token = self.organizations_backend.list_create_account_status(
            states=self._get_param("States"),
            next_token=self._get_param("NextToken"),
            max_results=self._get_int_param("MaxResults"),
        )
        result = {
            "CreateAccountStatuses": [_create_account_status(a) for a in accounts],
            "NextToken": next_token,
        }
        return ActionResult(result)

    def list_accounts(self) -> ActionResult:
        max_results = self._get_int_param("MaxResults")
        next_token = self._get_param("NextToken")
        accounts, next_token = self.organizations_backend.list_accounts(
            max_results=max_results, next_token=next_token
        )
        result = {"Accounts": [_account(a) for a in accounts], "NextToken": next_token}
        return ActionResult(result)

    def list_accounts_for_parent(self) -> ActionResult:
        max_results = self._get_int_param("MaxResults")
        next_token = self._get_param("NextToken")
        parent_id = self._get_param("ParentId")
        accounts, next_token = self.organizations_backend.list_accounts_for_parent(
            max_results=max_results, next_token=next_token, parent_id=parent_id
        )
        result = {"Accounts": [_account(a) for a in accounts], "NextToken": next_token}
        return ActionResult(result)

    def move_account(self) -> ActionResult:
        self.organizations_backend.move_account(
            account_id=self._get_param("AccountId"),
            source_parent_id=self._get_param("SourceParentId"),
            destination_parent_id=self._get_param("DestinationParentId"),
        )
        return EmptyResult()

    def list_children(self) -> ActionResult:
        children = self.organizations_backend.list_children(
            parent_id=self._get_param("ParentId"),
            child_type=self._get_param("ChildType"),
        )
        result = {"Children": [{"Id": c.id, "Type": c.type} for c in children]}
        return ActionResult(result)

    def create_policy(self) -> ActionResult:
        policy = self.organizations_backend.create_policy(
            content=self._get_param("Content"),
            description=self._get_param("Description"),
            name=self._get_param("Name"),
            policy_type=self._get_param("Type"),
            tags=self._get_param("Tags"),
        )
        return ActionResult({"Policy": _policy(policy)})

    def describe_policy(self) -> ActionResult:
        policy = self.organizations_backend.describe_policy(
            policy_id=self._get_param("PolicyId")
        )
        return ActionResult({"Policy": _policy(policy)})

    def update_policy(self) -> ActionResult:
        policy = self.organizations_backend.update_policy(
            policy_id=self._get_param("PolicyId"),
            name=self._get_param("Name"),
            description=self._get_param("Description"),
            content=self._get_param("Content"),
        )
        return ActionResult({"Policy": _policy(policy)})

    def attach_policy(self) -> ActionResult:
        self.organizations_backend.attach_policy(
            policy_id=self._get_param("PolicyId"),
            target_id=self._get_param("TargetId"),
        )
        return EmptyResult()

    def list_policies(self) -> ActionResult:
        policy_type = self._get_param("Filter")
        max_results = self._get_int_param("MaxResults")
        next_token = self._get_param("NextToken")
        policies, next_token = self.organizations_backend.list_policies(
            policy_type=policy_type, max_results=max_results, next_token=next_token
        )
        result = {
            "Policies": [_policy_summary(p) for p in policies],
            "NextToken": next_token,
        }
        return ActionResult(result)

    def delete_policy(self) -> ActionResult:
        self.organizations_backend.delete_policy(policy_id=self._get_param("PolicyId"))
        return EmptyResult()

    def list_policies_for_target(self) -> ActionResult:
        target_id = self._get_param("TargetId")
        policy_type = self._get_param("Filter")
        max_results = self._get_int_param("MaxResults")
        next_token = self._get_param("NextToken")
        policies, next_token = self.organizations_backend.list_policies_for_target(
            target_id=target_id,
            policy_type=policy_type,
            max_results=max_results,
            next_token=next_token,
        )
        result = {
            "Policies": [_policy_summary(p) for p in policies],
            "NextToken": next_token,
        }
        return ActionResult(result)

    def list_targets_for_policy(self) -> ActionResult:
        targets = self.organizations_backend.list_targets_for_policy(
            policy_id=self._get_param("PolicyId")
        )
        result = {
            "Targets": [
                {"TargetId": t.id, "Arn": t.arn, "Name": t.name, "Type": t.type}
                for t in targets
            ]
        }
        return ActionResult(result)

    def tag_resource(self) -> ActionResult:
        self.organizations_backend.tag_resource(
            resource_id=self._get_param("ResourceId"), tags=self._get_param("Tags")
        )
        return EmptyResult()

    def list_tags_for_resource(self) -> ActionResult:
        tags = self.organizations_backend.list_tags_for_resource(
            resource_id=self._get_param("ResourceId")
        )
        result = {"Tags": [{"Key": k, "Value": v} for k, v in tags.items()]}
        return ActionResult(result)

    def untag_resource(self) -> ActionResult:
        self.organizations_backend.untag_resource(
            resource_id=self._get_param("ResourceId"),
            tag_keys=self._get_param("TagKeys"),
        )
        return EmptyResult()

    def enable_aws_service_access(self) -> ActionResult:
        self.organizations_backend.enable_aws_service_access(
            service_principal=self._get_param("ServicePrincipal")
        )
        return EmptyResult()

    def list_aws_service_access_for_organization(self) -> ActionResult:
        services = self.organizations_backend.list_aws_service_access_for_organization()
        result = {
            "EnabledServicePrincipals": [
                {"ServicePrincipal": s.service_principal, "DateEnabled": s.date_enabled}
                for s in services
            ]
        }
        return ActionResult(result)

    def disable_aws_service_access(self) -> ActionResult:
        self.organizations_backend.disable_aws_service_access(
            service_principal=self._get_param("ServicePrincipal")
        )
        return EmptyResult()

    def register_delegated_administrator(self) -> ActionResult:
        self.organizations_backend.register_delegated_administrator(
            account_id=self._get_param("AccountId"),
            service_principal=self._get_param("ServicePrincipal"),
        )
        return EmptyResult()

    def list_delegated_administrators(self) -> ActionResult:
        admins = self.organizations_backend.list_delegated_administrators(
            service_principal=self._get_param("ServicePrincipal")
        )
        result = {
            "DelegatedAdministrators": [
                {**_account(a.account), "DelegationEnabledDate": a.enabled_date}
                for a in admins
            ]
        }
        return ActionResult(result)

    def list_delegated_services_for_account(self) -> ActionResult:
        services = self.organizations_backend.list_delegated_services_for_account(
            account_id=self._get_param("AccountId")
        )
        result = {
            "DelegatedServices": [
                {"ServicePrincipal": principal, "DelegationEnabledDate": enabled}
                for principal, enabled in services.items()
            ]
        }
        return ActionResult(result)

    def deregister_delegated_administrator(self) -> ActionResult:
        self.organizations_backend.deregister_delegated_administrator(
            account_id=self._get_param("AccountId"),
            service_principal=self._get_param("ServicePrincipal"),
        )
        return EmptyResult()

    def enable_policy_type(self) -> ActionResult:
        root = self.organizations_backend.enable_policy_type(
            root_id=self._get_param("RootId"),
            policy_type=self._get_param("PolicyType"),
        )
        return ActionResult({"Root": _root(root)})

    def disable_policy_type(self) -> ActionResult:
        root = self.organizations_backend.disable_policy_type(
            root_id=self._get_param("RootId"),
            policy_type=self._get_param("PolicyType"),
        )
        return ActionResult({"Root": _root(root)})

    def detach_policy(self) -> ActionResult:
        self.organizations_backend.detach_policy(
            policy_id=self._get_param("PolicyId"),
            target_id=self._get_param("TargetId"),
        )
        return EmptyResult()

    def remove_account_from_organization(self) -> ActionResult:
        self.organizations_backend.remove_account_from_organization(
            account_id=self._get_param("AccountId")
        )
        return EmptyResult()
