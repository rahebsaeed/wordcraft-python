# Errors

All library errors derive from `WordCraftError`.

```python
from wordcraft import WordCraftError, CommandError, InvalidParamsError

try:
    ...
except CommandError as exc:
    print(exc.code, exc.command, exc.message)
```

## Engine and protocol errors

::: wordcraft.errors.WordCraftError

::: wordcraft.errors.EngineNotFoundError

::: wordcraft.errors.BridgeStartupError

::: wordcraft.errors.BridgeClosedError

::: wordcraft.errors.BridgeTimeoutError

::: wordcraft.errors.ProtocolError

::: wordcraft.errors.DocumentClosedError

## Command errors

::: wordcraft.errors.CommandError

::: wordcraft.errors.UnknownCommandError

::: wordcraft.errors.InvalidParamsError

::: wordcraft.errors.DisabledCommandError

::: wordcraft.errors.CommandFailedError

::: wordcraft.errors.ClipboardEmptyError
