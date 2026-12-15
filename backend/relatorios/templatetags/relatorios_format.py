from decimal import Decimal, InvalidOperation

from django import template


register = template.Library()


@register.filter
def br_number(value, decimal_places=0):
    if value is None or value == "":
        return "-"
    try:
        places = int(decimal_places)
        number = Decimal(str(value))
        formatted = f"{number:,.{places}f}"
    except (InvalidOperation, TypeError, ValueError):
        return value
    return formatted.replace(",", "\0").replace(".", ",").replace("\0", ".")