"""
Builds the Gemini model explicitly via GoogleModel + GoogleProvider, passing
our API key directly - rather than relying on a model-string shorthand prefix
(e.g. "google:" vs the older "google-gla:") or on pydantic-ai auto-detecting
an environment variable name (GEMINI_API_KEY vs GOOGLE_API_KEY). This avoids
both classes of version-drift issue in one place.
"""

from pydantic_ai.models.google import GoogleModel
from pydantic_ai.providers.google import GoogleProvider

from config import settings


def build_gemini_model() -> GoogleModel:
    provider = GoogleProvider(api_key=settings.gemini.api_key)
    return GoogleModel(settings.gemini.model, provider=provider)
