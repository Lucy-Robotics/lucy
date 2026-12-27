use std::net::{Ipv4Addr, TcpListener, UdpSocket};
use std::ops::RangeInclusive;

/// Dedicated range for per-instance TCP ports allocated by lucyd (`%p`).
pub const PORT_RANGE: RangeInclusive<u16> = 21000..=21999;

/// A tcp port no other lucyd of the machine can give while this value lives. It holds the udp
/// port of the same number: the unit needs the tcp one, and the system frees it after a crash.
#[derive(Debug)]
pub struct PortClaim {
    port: u16,
    _udp: UdpSocket,
}

impl PortClaim {
    pub fn first_free() -> Option<PortClaim> {
        PORT_RANGE
            .filter_map(PortClaim::hold)
            .find(|claim| TcpListener::bind((Ipv4Addr::LOCALHOST, claim.port)).is_ok())
    }

    /// Takes a port back after a crash, without a look at its tcp side: the killed unit may
    /// still be closing it.
    pub fn recorded(port: u16) -> Option<PortClaim> {
        PORT_RANGE
            .contains(&port)
            .then_some(port)
            .and_then(PortClaim::hold)
    }

    fn hold(port: u16) -> Option<PortClaim> {
        let udp = UdpSocket::bind((Ipv4Addr::LOCALHOST, port)).ok()?;
        Some(PortClaim { port, _udp: udp })
    }

    pub fn port(&self) -> u16 {
        self.port
    }
}
