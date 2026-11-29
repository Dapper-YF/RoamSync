import errno
import socket
import ssl

import httpx
import pytest
from openai import APIConnectionError
from app.connection_diagnostics import network_failure_reason
from app.assistant_reliability import error_details
from app.drafts.service import _safe_failure


@pytest.mark.parametrize('cause,expected',[
    (socket.gaierror(-2,'SECRET'),'dns_resolution_failed'),
    (ssl.SSLCertVerificationError('SECRET'),'tls_certificate_verification_failed'),
    (ssl.SSLError('SECRET'),'tls_error'),
    (httpx.ProxyError('SECRET'),'proxy_connection_failed'),
    (ConnectionRefusedError(errno.ECONNREFUSED,'SECRET'),'connection_refused'),
    (OSError(10061,'SECRET'),'connection_refused'),
    (OSError(errno.ENETUNREACH,'SECRET'),'network_unreachable'),
    (httpx.ConnectTimeout('SECRET'),'connect_timeout'),
    (httpx.ReadTimeout('SECRET'),'read_timeout'),
])
def test_bounded_network_phase_survives_sdk_wrapper_without_private_text(cause,expected):
    error=APIConnectionError(request=httpx.Request('POST','https://SECRET.example/private?key=SECRET'))
    error.__cause__=cause
    assert network_failure_reason(error)==expected
    for detail in (error_details(error),_safe_failure(error)):
        assert detail['network_reason']==expected
        assert 'SECRET' not in str(detail) and 'https://' not in str(detail)


def test_error_message_cannot_supply_diagnosis_and_cycle_is_bounded():
    error=ValueError('connection refused; DNS failed; SECRET')
    error.__cause__=error
    assert network_failure_reason(error) is None
    assert 'network_reason' not in error_details(error)


def test_want_read_during_connect_timeout_is_not_a_tls_failure():
    error=httpx.ConnectTimeout('SECRET')
    error.__context__=ssl.SSLWantReadError('SECRET')
    assert network_failure_reason(error)=='connect_timeout'
