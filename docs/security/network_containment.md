# Network containment

Host-published backend, frontend and SearXNG ports bind to IPv4 loopback by default.
Vite and standalone Uvicorn also default to loopback. Container services retain
their private Docker communication paths.

Remote browser API requests use the frontend's same-origin `/api` proxy. Direct
backend access requires an explicit operator decision. Secure mobile access is
deferred pending authorised identity/device policy verification. Keep Tailscale
Serve and Funnel disabled until that review is complete.

Local verification covered frontend and backend health, frontend API proxying,
internal SearXNG connectivity, and rejection through LAN and Tailscale IPv4/IPv6
interfaces. The legacy backend firewall allowance was disabled by the operator.

Recovery backup and restore verification completed before containment. Private
backup inventory, locations and recovery notes remain with the operator. Before
deployment, obtain those notes and preserve existing data and Docker volumes.

Rollback requires an explicit review of which interfaces should be reachable.
Reverse only the relevant binding/proxy configuration and repeat connectivity
checks. Keep private data and credential files outside version control.
