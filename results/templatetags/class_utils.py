"""Template helpers for class-level lookups.

`get_item` is the standard Django recipe for "look up a key on a dict in
a template without writing a one-off view per page". It's tiny enough
to ship here rather than pull in `django-jinja` or similar.
"""
from __future__ import annotations

from django import template

register = template.Library()


@register.filter
def get_item(mapping, key):
    """`{{ some_dict|get_item:some_key }}` returns the dict's value or ''.

    Returns an empty string for missing keys (instead of None) so the
    template can pipe straight into `|default:` without ceremony.
    """
    if mapping is None:
        return ""
    try:
        return mapping.get(key, "")
    except AttributeError:
        return ""
