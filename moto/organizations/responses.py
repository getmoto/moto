import json

from moto.core.responses import BaseResponse

from .models import OrganizationsBackend, organizations_backends


class OrganizationsResponse(BaseResponse):
    def __init__(self) -> None:
        super().__init__(service_name="organizations")
        self.automated_parameter_parsing = True

    @property
    def organizations_backend(self) -> OrganizationsBackend:
        return organizations_backends[self.current_account][self.partition]

    def create_organization(self) -> str:
        return json.dumps(
            self.organizations_backend.create_organization(
                region=self.region, feature_set=self._get_param("FeatureSet")
            )
        )

    def describe_organization(self) -> str:
        return json.dumps(self.organizations_backend.describe_organization())

    def delete_organization(self) -> str:
        self.organizations_backend.delete_organization()
        return "{}"

    def list_roots(self) -> str:
        return json.dumps(self.organizations_backend.list_roots())

    def create_organizational_unit(self) -> str:
        return json.dumps(
            self.organizations_backend.create_organizational_unit(
                parent_id=self._get_param("ParentId"),
                name=self._get_param("Name"),
                tags=self._get_param("Tags"),
            )
        )

    def delete_organizational_unit(self) -> str:
        self.organizations_backend.delete_organizational_unit(
            organizational_unit_id=self._get_param("OrganizationalUnitId")
        )
        return "{}"

    def update_organizational_unit(self) -> str:
        return json.dumps(
            self.organizations_backend.update_organizational_unit(
                organizational_unit_id=self._get_param("OrganizationalUnitId"),
                name=self._get_param("Name"),
            )
        )

    def describe_organizational_unit(self) -> str:
        return json.dumps(
            self.organizations_backend.describe_organizational_unit(
                organizational_unit_id=self._get_param("OrganizationalUnitId")
            )
        )

    def list_organizational_units_for_parent(self) -> str:
        max_results = self._get_int_param("MaxResults")
        next_token = self._get_param("NextToken")
        parent_id = self._get_param("ParentId")
        (
            ous,
            next_token,
        ) = self.organizations_backend.list_organizational_units_for_parent(
            max_results=max_results, next_token=next_token, parent_id=parent_id
        )
        response = {
            "OrganizationalUnits": [
                {"Id": ou.id, "Arn": ou.arn, "Name": ou.name} for ou in ous
            ],
            "NextToken": next_token,
        }
        return json.dumps(response)

    def list_parents(self) -> str:
        return json.dumps(
            self.organizations_backend.list_parents(child_id=self._get_param("ChildId"))
        )

    def create_account(self) -> str:
        return json.dumps(
            self.organizations_backend.create_account(
                account_name=self._get_param("AccountName"),
                email=self._get_param("Email"),
                role_name=self._get_param("RoleName"),
                tags=self._get_param("Tags"),
            )
        )

    def close_account(self) -> str:
        self.organizations_backend.close_account(
            account_id=self._get_param("AccountId")
        )
        return "{}"

    def describe_account(self) -> str:
        return json.dumps(
            self.organizations_backend.describe_account(
                account_id=self._get_param("AccountId")
            )
        )

    def describe_create_account_status(self) -> str:
        return json.dumps(
            self.organizations_backend.describe_create_account_status(
                create_account_request_id=self._get_param("CreateAccountRequestId")
            )
        )

    def list_create_account_status(self) -> str:
        return json.dumps(
            self.organizations_backend.list_create_account_status(
                states=self._get_param("States"),
                next_token=self._get_param("NextToken"),
                max_results=self._get_int_param("MaxResults"),
            )
        )

    def list_accounts(self) -> str:
        max_results = self._get_int_param("MaxResults")
        next_token = self._get_param("NextToken")
        accounts, next_token = self.organizations_backend.list_accounts(
            max_results=max_results, next_token=next_token
        )
        response = {"Accounts": accounts, "NextToken": next_token}
        return json.dumps(response)

    def list_accounts_for_parent(self) -> str:
        max_results = self._get_int_param("MaxResults")
        next_token = self._get_param("NextToken")
        parent_id = self._get_param("ParentId")
        accounts, next_token = self.organizations_backend.list_accounts_for_parent(
            max_results=max_results, next_token=next_token, parent_id=parent_id
        )
        response = {
            "Accounts": [a.describe() for a in accounts],
            "NextToken": next_token,
        }
        return json.dumps(response)

    def move_account(self) -> str:
        self.organizations_backend.move_account(
            account_id=self._get_param("AccountId"),
            source_parent_id=self._get_param("SourceParentId"),
            destination_parent_id=self._get_param("DestinationParentId"),
        )
        return "{}"

    def list_children(self) -> str:
        return json.dumps(
            self.organizations_backend.list_children(
                parent_id=self._get_param("ParentId"),
                child_type=self._get_param("ChildType"),
            )
        )

    def create_policy(self) -> str:
        return json.dumps(
            self.organizations_backend.create_policy(
                content=self._get_param("Content"),
                description=self._get_param("Description"),
                name=self._get_param("Name"),
                policy_type=self._get_param("Type"),
                tags=self._get_param("Tags"),
            )
        )

    def describe_policy(self) -> str:
        return json.dumps(
            self.organizations_backend.describe_policy(
                policy_id=self._get_param("PolicyId")
            )
        )

    def update_policy(self) -> str:
        return json.dumps(
            self.organizations_backend.update_policy(
                policy_id=self._get_param("PolicyId"),
                name=self._get_param("Name"),
                description=self._get_param("Description"),
                content=self._get_param("Content"),
            )
        )

    def attach_policy(self) -> str:
        self.organizations_backend.attach_policy(
            policy_id=self._get_param("PolicyId"), target_id=self._get_param("TargetId")
        )
        return "{}"

    def list_policies(self) -> str:
        policy_type = self._get_param("Filter")
        max_results = self._get_int_param("MaxResults")
        next_token = self._get_param("NextToken")
        policies, next_token = self.organizations_backend.list_policies(
            policy_type=policy_type, max_results=max_results, next_token=next_token
        )
        response = {"Policies": policies, "NextToken": next_token}
        return json.dumps(response)

    def delete_policy(self) -> str:
        self.organizations_backend.delete_policy(policy_id=self._get_param("PolicyId"))
        return json.dumps({})

    def list_policies_for_target(self) -> str:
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
        response = {"Policies": policies, "NextToken": next_token}
        return json.dumps(response)

    def list_targets_for_policy(self) -> str:
        return json.dumps(
            self.organizations_backend.list_targets_for_policy(
                policy_id=self._get_param("PolicyId")
            )
        )

    def tag_resource(self) -> str:
        self.organizations_backend.tag_resource(
            resource_id=self._get_param("ResourceId"), tags=self._get_param("Tags")
        )
        return "{}"

    def list_tags_for_resource(self) -> str:
        return json.dumps(
            self.organizations_backend.list_tags_for_resource(
                resource_id=self._get_param("ResourceId")
            )
        )

    def untag_resource(self) -> str:
        self.organizations_backend.untag_resource(
            resource_id=self._get_param("ResourceId"),
            tag_keys=self._get_param("TagKeys"),
        )
        return "{}"

    def enable_aws_service_access(self) -> str:
        self.organizations_backend.enable_aws_service_access(
            service_principal=self._get_param("ServicePrincipal")
        )
        return "{}"

    def list_aws_service_access_for_organization(self) -> str:
        return json.dumps(
            self.organizations_backend.list_aws_service_access_for_organization()
        )

    def disable_aws_service_access(self) -> str:
        self.organizations_backend.disable_aws_service_access(
            service_principal=self._get_param("ServicePrincipal")
        )
        return "{}"

    def register_delegated_administrator(self) -> str:
        self.organizations_backend.register_delegated_administrator(
            account_id=self._get_param("AccountId"),
            service_principal=self._get_param("ServicePrincipal"),
        )
        return "{}"

    def list_delegated_administrators(self) -> str:
        return json.dumps(
            self.organizations_backend.list_delegated_administrators(
                service_principal=self._get_param("ServicePrincipal")
            )
        )

    def list_delegated_services_for_account(self) -> str:
        return json.dumps(
            self.organizations_backend.list_delegated_services_for_account(
                account_id=self._get_param("AccountId")
            )
        )

    def deregister_delegated_administrator(self) -> str:
        self.organizations_backend.deregister_delegated_administrator(
            account_id=self._get_param("AccountId"),
            service_principal=self._get_param("ServicePrincipal"),
        )
        return "{}"

    def enable_policy_type(self) -> str:
        return json.dumps(
            self.organizations_backend.enable_policy_type(
                root_id=self._get_param("RootId"),
                policy_type=self._get_param("PolicyType"),
            )
        )

    def disable_policy_type(self) -> str:
        return json.dumps(
            self.organizations_backend.disable_policy_type(
                root_id=self._get_param("RootId"),
                policy_type=self._get_param("PolicyType"),
            )
        )

    def detach_policy(self) -> str:
        self.organizations_backend.detach_policy(
            policy_id=self._get_param("PolicyId"), target_id=self._get_param("TargetId")
        )
        return "{}"

    def remove_account_from_organization(self) -> str:
        self.organizations_backend.remove_account_from_organization(
            account_id=self._get_param("AccountId")
        )
        return "{}"
