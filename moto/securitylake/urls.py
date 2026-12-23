"""securitylake base URL and path."""

from .responses import SecurityLakeResponse

url_bases = [
    r"https?://securitylake\.(.+)\.amazonaws\.com",
]

url_paths = {
    "{0}/.*$": SecurityLakeResponse.dispatch,
}
