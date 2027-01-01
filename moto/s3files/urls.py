"""s3files base URL and path."""

from .responses import S3FilesResponse

url_bases = [
    r"https?://s3files\.(.+)\.api\.aws",
]

url_paths = {
    "{0}/.*$": S3FilesResponse.dispatch,
}
