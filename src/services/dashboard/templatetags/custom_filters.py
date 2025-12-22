# src/services/dashboard/templatetags/custom_filters.py
from django import template

register = template.Library()

@register.filter
def humanize_key(value):
    """
    Converts snake_case or similar keys to human-readable format.
    Example: 'id_number' → 'Id Number'
    """
    if not value:
        return value
    # Replace underscores with spaces and capitalize each word
    return value.replace('_', ' ').title()