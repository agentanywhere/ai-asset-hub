"""List models through the public Python client."""
import os

from ai_asset_hub import Client

client = Client(
    base_url=os.environ.get("AHUB_BASE_URL", "http://localhost:9001"),
    api_key=os.environ["AHUB_API_KEY"],
)

for model in client.iter_models():
    print(model["id"], model["name"])
