"""route53recoverycontrolconfig base URL and path."""

from .responses import Route53RecoveryControlConfigResponse

url_bases = [
    r"https?://route53-recovery-control-config\.(.+)\.amazonaws\.com",
]

# ARNs in the path are URL-encoded and contain '/', so ARN groups use '.+'.
url_paths = {
    "{0}/cluster$": Route53RecoveryControlConfigResponse.dispatch,
    "{0}/cluster/(?P<ClusterArn>.+)$": Route53RecoveryControlConfigResponse.dispatch,
    "{0}/controlpanel$": Route53RecoveryControlConfigResponse.dispatch,
    "{0}/controlpanels$": Route53RecoveryControlConfigResponse.dispatch,
    "{0}/controlpanel/(?P<ControlPanelArn>.+)$": Route53RecoveryControlConfigResponse.dispatch,
    "{0}/tags/(?P<ResourceArn>.+)$": Route53RecoveryControlConfigResponse.dispatch,
}
