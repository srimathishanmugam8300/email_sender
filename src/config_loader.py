import json
from pathlib import Path


class ConfigError(Exception):
    """Raised when configuration files are missing or invalid."""


REQUIRED_COMPANY_FIELDS = [
    "company_name",
    "address",
    "contact_email",
    "phone_number",
    "business_hours",
    "website",
    "policies",
    "brand_tone",
]

REQUIRED_PRODUCT_FIELDS = [
    "product_name",
    "description",
    "price",
    "availability",
    "categories",
    "faqs",
    "return_refund_details",
    "shipping_information",
]


def _load_json(path: Path):
    if not path.exists():
        raise ConfigError(f"Missing config file: {path}")

    try:
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Invalid JSON in {path}: {exc}") from exc


def _validate_required_fields(data: dict, required_fields: list[str], config_name: str):
    missing = [field for field in required_fields if field not in data]
    if missing:
        raise ConfigError(f"{config_name} is missing required fields: {', '.join(missing)}")


def load_company_details(company_path: Path) -> dict:
    company_details = _load_json(company_path)

    if not isinstance(company_details, dict):
        raise ConfigError("company_details.json must contain a JSON object")

    _validate_required_fields(company_details, REQUIRED_COMPANY_FIELDS, "company_details.json")
    return company_details


def load_product_details(product_path: Path) -> dict:
    product_details = _load_json(product_path)

    if not isinstance(product_details, dict):
        raise ConfigError("product_details.json must contain a JSON object")

    products = product_details.get("products")
    if not isinstance(products, list) or not products:
        raise ConfigError("product_details.json must include a non-empty 'products' list")

    for index, product in enumerate(products, start=1):
        if not isinstance(product, dict):
            raise ConfigError(f"Product at index {index} must be a JSON object")
        _validate_required_fields(product, REQUIRED_PRODUCT_FIELDS, f"product #{index}")

    return product_details

