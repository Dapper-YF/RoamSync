"""Bounded connection phases from exception types/errno, never messages/URLs."""
import errno
import socket
import ssl

import httpx


def network_failure_reason(error):
    chain, seen = [], set()
    while error is not None and id(error) not in seen and len(chain) < 8:
        seen.add(id(error))
        chain.append(error)
        error = error.__cause__ or error.__context__
    # Prefer a known underlying cause to a generic transport wrapper.
    for item in reversed(chain):
        if isinstance(item, socket.gaierror):
            return "dns_resolution_failed"
        if isinstance(item, ssl.SSLCertVerificationError):
            return "tls_certificate_verification_failed"
        if isinstance(item, ssl.SSLError) and not isinstance(item, (ssl.SSLWantReadError, ssl.SSLWantWriteError)):
            return "tls_error"
        if isinstance(item, OSError):
            if item.errno in {errno.ECONNREFUSED, 10061}:
                return "connection_refused"
            if item.errno in {errno.ENETUNREACH, errno.EHOSTUNREACH, 10051, 10065}:
                return "network_unreachable"
        if isinstance(item, httpx.ProxyError):
            return "proxy_connection_failed"
        if isinstance(item, httpx.ConnectTimeout):
            return "connect_timeout"
        if isinstance(item, httpx.ReadTimeout):
            return "read_timeout"
    return None
