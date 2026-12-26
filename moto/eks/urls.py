from .responses import EKSResponse

url_bases = [
    r"https?://eks\.(.+)\.amazonaws.com",
]

url_paths = {
    "{0}/.*$": EKSResponse.dispatch,
}
