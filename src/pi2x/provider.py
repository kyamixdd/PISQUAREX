"""Provider contract compatibility shim."""
from .providers.base import ChatProvider, ProviderError, load_provider

__all__=["ChatProvider","ProviderError","load_provider"]
