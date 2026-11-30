"""docdb-elastic base URL and path."""

from .responses import DocDBElasticResponse

url_bases = [
    r"https?://docdb-elastic\.(.+)\.amazonaws\.com",
]

url_paths = {
    "{0}/.*$": DocDBElasticResponse.dispatch,
}
