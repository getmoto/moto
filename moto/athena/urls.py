from .responses import AthenaResponse

url_bases = [r"https?://athena\.(.+)\.amazonaws\.com"]

url_paths = {
    # JSON protocol (legacy clients)
    "{0}/$": AthenaResponse.dispatch,
    # REST-JSON protocol
    "{0}/.*$": AthenaResponse.dispatch,
}
