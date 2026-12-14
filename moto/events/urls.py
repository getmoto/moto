from .responses import EventsHandler

url_bases = [r"https?://events\.(.+)\.amazonaws\.com"]

url_paths = {
    "{0}/$": EventsHandler.dispatch,  # json protocol
    "{0}/.*": EventsHandler.dispatch,  # cbor protocol
}
