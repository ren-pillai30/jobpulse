import ipaddress
import os
import socket
from typing import Optional
from urllib.parse import urlparse

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict


load_dotenv(override=True)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./jobpulse.db"
    gemini_api_key: Optional[str] = None
    groq_api_key: Optional[str] = None
    resend_api_key: Optional[str] = None
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    cross_encoder_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"


def validate_discord_webhook(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except ValueError:
        return False

    if parsed.scheme != "https" or parsed.username or parsed.password:
        return False
    if parsed.hostname not in {"discord.com", "discordapp.com"}:
        return False
    if parsed.port not in {None, 443}:
        return False
    if not parsed.path.startswith("/api/webhooks/"):
        return False

    try:
        addresses = socket.getaddrinfo(parsed.hostname, 443)
    except socket.gaierror:
        return False

    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            return False
    return True
