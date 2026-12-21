"""Shared beta configuration. Also usable on the operator host without web dependencies."""

import os
import re
from dataclasses import dataclass, field

CALLBACK = "/auth/callback"


@dataclass(frozen=True)
class Settings:
    origin: str
    client: str
    secret: str = field(repr=False)
    binding_key: str = field(repr=False)

    def __post_init__(self):
        if not re.fullmatch(
            r"https://(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", self.origin
        ):
            raise ValueError("RYVEX_ORIGIN must be an exact lowercase HTTPS origin without a path")
        if not re.fullmatch(r"[A-Za-z0-9-]{6,200}\.apps\.googleusercontent\.com", self.client):
            raise ValueError("Configure a Google web client ID")
        if not self.secret.strip() or not re.fullmatch(r"[0-9a-f]{64}", self.binding_key):
            raise ValueError("Configure a client secret and a stable 32-byte hex identity key")

    @classmethod
    def environment(cls):
        return cls(
            *(
                os.getenv("RYVEX_" + key, "")
                for key in ("ORIGIN", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "IDENTITY_KEY")
            )
        )
