"""Field key limit for new cost history writes."""

from app.services.cost_field_filter import cost_field_keys_from_card_schema

MAX_COST_HISTORY_KEY_LENGTH = 64


def has_invalid_cost_key(fields_schema: object, stored_schema: object = None) -> bool:
    """Only new cost keys must fit. Existing keys may predate the limit."""
    new_keys = cost_field_keys_from_card_schema(fields_schema) - cost_field_keys_from_card_schema(
        stored_schema
    )
    return any(len(key) > MAX_COST_HISTORY_KEY_LENGTH for key in new_keys)
