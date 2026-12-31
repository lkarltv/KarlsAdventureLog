"""``adventurelog-mcp`` serves over HTTP; ``adventurelog-mcp --stdio`` talks to the program that started it."""

from __future__ import annotations

import os
import sys

from mcp.server.transport_security import TransportSecuritySettings

from .app import build_server
from .tools import load


def http_app():
    load()
    # Without a list any Host is fine: a web page that tricks a browser into calling this server still
    # has no key to send.
    hosts = [host.strip() for host in os.environ.get('MCP_ALLOWED_HOSTS', '').split(',') if host.strip()]
    return build_server().streamable_http_app(
        # Every request stands alone, so a restart of this container breaks no conversation, and plain JSON
        # answers get through every proxy.
        stateless_http=True, json_response=True,
        # Tracks and photos are sent through here.
        max_request_body_size=64 * 1024 * 1024,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=bool(hosts), allowed_hosts=hosts,
            allowed_origins=[f'{scheme}://{host}' for host in hosts for scheme in ('http', 'https')],
        ),
        host='0.0.0.0',
    )


def main():
    if '--stdio' in sys.argv[1:]:
        load()
        build_server().run('stdio')
        return
    import uvicorn

    uvicorn.run(http_app(), host='0.0.0.0', port=int(os.environ.get('MCP_PORT', '8017')), log_level='warning')


if __name__ == '__main__':
    main()
