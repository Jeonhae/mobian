from typing import Any

import keyring
from keyring.errors import PasswordDeleteError


class SecretStore:
    def __init__(
        self,
        *,
        service: str = "mobian",
        username: str = "api-key",
        backend: Any | None = None,
    ) -> None:
        self.service = service
        self.username = username
        self.backend = backend or keyring

    def get(self) -> str | None:
        return self.backend.get_password(self.service, self.username)

    def set(self, secret: str) -> None:
        self.backend.set_password(self.service, self.username, secret)

    def delete(self) -> None:
        try:
            self.backend.delete_password(self.service, self.username)
        except PasswordDeleteError:
            return
