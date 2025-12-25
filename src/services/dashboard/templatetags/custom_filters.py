# src/services/dashboard/templatetags/custom_filters.py
from django import template
from django.template.defaultfilters import stringfilter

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


from django import template

register = template.Library()

@register.filter
def float(value):
    """Safely convert a value to float. Returns 0.0 on failure."""
    if value is None:
        return 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0
    


@register.filter
@stringfilter
def humanize_key(value):
    """
    Converts a snake_case or underscore-separated key into a human-readable title.
    e.g. "date_of_birth" → "Date of Birth"
         "id_number"      → "ID Number"
    """
    if not value:
        return ""
    # Replace underscores with spaces and title-case
    return value.replace('_', ' ').replace('-', ' ').title()