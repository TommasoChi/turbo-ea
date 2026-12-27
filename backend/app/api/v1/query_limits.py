"""Bounds on query parameters."""

# Per key, matching the card ID query budget on GET /relations.
MAX_QUERY_VALUES = 500

# Match the existing card-logo refs and portal filter budgets for the whole CSV.
MAX_CSV_CHARS = 8192
# Free text can search across several attributes. Sort keys are fixed column names.
MAX_SEARCH_CHARS = 500
MAX_SORT_CHARS = 64
