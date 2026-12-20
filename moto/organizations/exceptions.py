from moto.core.exceptions import ServiceException


class OrganizationsClientError(ServiceException):
    pass


class AccountAlreadyRegisteredException(OrganizationsClientError):
    code = "AccountAlreadyRegisteredException"
    message = "The provided account is already a delegated administrator for your organization."


class AccountAlreadyClosedException(OrganizationsClientError):
    code = "AccountAlreadyClosedException"
    message = "The provided account is already closed."


class AccountNotRegisteredException(OrganizationsClientError):
    code = "AccountNotRegisteredException"
    message = "The provided account is not a registered delegated administrator for your organization."


class AccountNotFoundException(OrganizationsClientError):
    code = "AccountNotFoundException"
    message = "You specified an account that doesn't exist."


class AlreadyInOrganizationException(OrganizationsClientError):
    code = "AlreadyInOrganizationException"
    message = "The provided account is already a member of an organization."


class AWSOrganizationsNotInUseException(OrganizationsClientError):
    code = "AWSOrganizationsNotInUseException"
    message = "Your account is not a member of an organization."


class ConstraintViolationException(OrganizationsClientError):
    code = "ConstraintViolationException"


class InvalidInputException(OrganizationsClientError):
    code = "InvalidInputException"


class DuplicateOrganizationalUnitException(OrganizationsClientError):
    code = "DuplicateOrganizationalUnitException"
    message = "An OU with the same name already exists."


class DuplicatePolicyException(OrganizationsClientError):
    code = "DuplicatePolicyException"
    message = "A policy with the same name already exists."


class OrganizationNotEmptyException(OrganizationsClientError):
    code = "OrganizationNotEmptyException"
    message = "To delete an organization you must first remove all member accounts (except the master)."


class OrganizationalUnitNotFoundException(OrganizationsClientError):
    code = "OrganizationalUnitNotFoundException"
    message = "You specified an organizational unit that doesn't exist."


class ParentNotFoundException(OrganizationsClientError):
    code = "ParentNotFoundException"
    message = "You specified parent that doesn't exist."


class PolicyInUseException(OrganizationsClientError):
    code = "PolicyInUseException"
    message = "The policy is attached to one or more entities. You must detach it from all roots, OUs, and accounts before performing this operation."


class PolicyTypeAlreadyEnabledException(OrganizationsClientError):
    code = "PolicyTypeAlreadyEnabledException"
    message = "The specified policy type is already enabled."


class PolicyTypeNotEnabledException(OrganizationsClientError):
    code = "PolicyTypeNotEnabledException"
    message = "This operation can be performed only for enabled policy types."


class RootNotFoundException(OrganizationsClientError):
    code = "RootNotFoundException"
    message = "You specified a root that doesn't exist."


class TargetNotFoundException(OrganizationsClientError):
    code = "TargetNotFoundException"
    message = "You specified a target that doesn't exist."


class PolicyNotFoundException(OrganizationsClientError):
    code = "PolicyNotFoundException"
