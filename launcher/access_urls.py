from .network_ips import network_ips
from .state import _status_url


def access_urls(pkg):
    url = _status_url(pkg)
    if not url:
        return []
    if pkg.id != "control_panel":
        return [url]
    return [url, *(url.replace("localhost", ip) for ip in network_ips())]
