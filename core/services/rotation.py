"""Several keys for one service, used as if they were one.

Google and OpenAI set their limits per project, not per key: keys from separate
projects each have their own, keys from one project share it.
"""

from collections.abc import Callable, Sequence

from core.texts import tr

from .client import CancelCheck, ServiceClient, Usage
from .content import Block
from .errors import ApiError


class RotatingClient:
    def __init__(self, clients: Sequence[ServiceClient]) -> None:
        self.clients = clients
        self.index = 0
        # Called with the number of the next key, how many there are, and why.
        self.on_key_switch: Callable[[int, int, str], None] | None = None

    @property
    def used(self) -> Usage:
        used = Usage()
        for client in self.clients:
            used = used.plus(client.used)
        return used

    def request_scripts(
        self,
        system_prompt: str,
        content: Sequence[Block],
        cancel_check: CancelCheck | None = None,
    ) -> str:
        """Ask with each key in turn, and sit out a limit only when every key has one."""
        total = len(self.clients)
        if total == 1:
            return self.clients[0].request_scripts(system_prompt, content, cancel_check)
        refusals: list[str] = []
        for sit_out_limit in [False] * total + [True]:
            client = self.clients[self.index]
            try:
                return client.request_scripts(system_prompt, content, cancel_check, sit_out_limit)
            except ApiError as error:
                if not error.key_exhausted:
                    raise
                refusals.append(tr("service-key-error", index=self.index + 1, error=error))
                self.index = (self.index + 1) % total
                if len(refusals) < total and self.on_key_switch:
                    self.on_key_switch(self.index + 1, total, str(error))
        raise ApiError(tr("service-all-api-keys-service", total=total) + " " + " | ".join(refusals))
