import functools
import ipaddress
import socket

CONTAINER_BRIDGES = ipaddress.ip_network("172.16.0.0/12")
LAN_PEER, TAILSCALE_PEER = "10.255.255.255", "100.100.100.100"


def _route_ip(peer):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect((peer, 1))
        except OSError:
            return []
        return [probe.getsockname()[0]]


def _hostname_ips():
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except OSError:
        return []
    return [info[4][0] for info in infos]


def reachable(ip):
    address = ipaddress.ip_address(ip)
    return not (address.is_loopback and address.is_link_local) and address not in CONTAINER_BRIDGES


@functools.cache
def network_ips():
    routed = _route_ip(LAN_PEER) + _route_ip(TAILSCALE_PEER)
    return list(dict.fromkeys(routed + [ip for ip in _hostname_ips() if reachable(ip)]))


if __name__ == "__main__":
    print(*network_ips())
