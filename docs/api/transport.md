# Transport

The transport layer locates the engine binary and speaks the line-delimited JSON
bridge protocol. Most callers use `Client` and `Document`; these functions are
available for tooling and diagnostics.

```python
from wordcraft import resolve_cli

print(resolve_cli())                        # explicit/env/bundled/PATH lookup
# resolve_cli("wordcraft-cli", env={"PATH": "/opt/wordcraft/bin"})
```

Lookup order: explicit argument, `WORDCRAFT_CLI`, bundled wheel binary, then
`wordcraft-cli` on `PATH`.

::: wordcraft.resolve_cli

::: wordcraft.transport.BridgeTransport
    options:
      members:
        - pid
        - stderr_tail
        - request
        - close
