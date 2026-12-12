import re
from decimal import Decimal

from .models import Product


UNIT_FACTORS = {
    'tb': ('bytes', Decimal('1000000000000')),
    'tib': ('bytes', Decimal(1024 ** 4)),
    'gb': ('bytes', Decimal('1000000000')),
    'gib': ('bytes', Decimal(1024 ** 3)),
    'mb': ('bytes', Decimal('1000000')),
    'mib': ('bytes', Decimal(1024 ** 2)),
    'kb': ('bytes', Decimal('1000')),
    'kib': ('bytes', Decimal(1024)),
    'ghz': ('frequency', Decimal('1000')),
    'mhz': ('frequency', Decimal('1')),
    'khz': ('frequency', Decimal('0.001')),
    'kw': ('power', Decimal('1000')),
    'w': ('power', Decimal('1')),
    'kg': ('mass', Decimal('1000')),
    'g': ('mass', Decimal('1')),
    'mg': ('mass', Decimal('0.001')),
    'hours': ('time', Decimal('3600')),
    'hour': ('time', Decimal('3600')),
    'hrs': ('time', Decimal('3600')),
    'hr': ('time', Decimal('3600')),
    'h': ('time', Decimal('3600')),
    'minutes': ('time', Decimal('60')),
    'minute': ('time', Decimal('60')),
    'mins': ('time', Decimal('60')),
    'min': ('time', Decimal('60')),
    'seconds': ('time', Decimal('1')),
    'second': ('time', Decimal('1')),
    'secs': ('time', Decimal('1')),
    'sec': ('time', Decimal('1')),
    's': ('time', Decimal('1')),
    'ms': ('time', Decimal('0.001')),
    'db': ('sound', Decimal('1')),
    '%': ('percent', Decimal('1')),
}

EFFICIENCY_LEVELS = {
    'standard': 0,
    'white': 0,
    'bronze': 1,
    'silver': 2,
    'gold': 3,
    'platinum': 4,
    'titanium': 5,
}


def _numeric_metric(value):
    match = re.search(
        r'(-?\d+(?:[.,]\d+)?)\s*([a-zA-Z%]+)?',
        str(value),
    )
    if not match:
        return None

    number = Decimal(match.group(1).replace(',', '.'))
    unit = (match.group(2) or '').casefold()
    if unit in UNIT_FACTORS:
        dimension, factor = UNIT_FACTORS[unit]
        return dimension, number * factor
    return (unit or 'scalar'), number


def comparison_best_indexes(
    spec_name,
    values,
    category_slug='',
    rule=None,
):
    # Highlight only values whose direction has a clear comparison meaning.
    if rule == 'availability':
        availability = [int(value) > 0 for value in values]
        if len(set(availability)) < 2:
            return []
        return [
            index for index, is_available in enumerate(availability)
            if is_available
        ]

    normalized_name = spec_name.casefold()
    if rule == 'lower':
        direction = 'lower'
    elif 'efficiency' in normalized_name:
        levels = [
            max(
                (
                    rank for label, rank in EFFICIENCY_LEVELS.items()
                    if label in str(value).casefold()
                ),
                default=None,
            )
            for value in values
        ]
        if any(level is None for level in levels):
            return []
        if len(set(levels)) < 2:
            return []
        best_level = max(levels)
        return [
            index for index, level in enumerate(levels)
            if level == best_level
        ]
    elif any(
        keyword in normalized_name
        for keyword in (
            'capacity',
            'frequency',
            'clock speed',
            'read speed',
            'write speed',
            'throughput',
            'bandwidth',
            'refresh rate',
            'battery life',
            'brightness',
            'resolution',
        )
    ):
        direction = 'higher'
    elif any(
        keyword in normalized_name
        for keyword in (
            'weight',
            'mass',
            'noise',
            'latency',
            'response time',
            'power consumption',
            'tdp',
        )
    ):
        direction = 'lower'
    elif 'wattage' in normalized_name and category_slug == 'psu':
        direction = 'higher'
    else:
        return []

    metrics = [_numeric_metric(value) for value in values]
    if not metrics or any(metric is None for metric in metrics):
        return []
    dimensions = {metric[0] for metric in metrics}
    if len(dimensions) != 1:
        return []

    numbers = [metric[1] for metric in metrics]
    if len(set(numbers)) < 2:
        return []
    best_number = min(numbers) if direction == 'lower' else max(numbers)
    return [
        index for index, number in enumerate(numbers)
        if number == best_number
    ]


def build_comparison_row(label, values, spec_name='', category_slug='', rule=None):
    return {
        'name': label,
        'values': values,
        'is_different': len(set(values)) > 1,
        'best_indexes': comparison_best_indexes(
            spec_name or label,
            values,
            category_slug=category_slug,
            rule=rule,
        ),
    }


def get_comparison_ids(request):
    # Keep comparison session values unique and limited to integer identifiers.
    raw_ids = request.session.get('product_comparison', [])
    if not isinstance(raw_ids, list):
        return []

    product_ids = []
    for product_id in raw_ids:
        if (
            isinstance(product_id, int)
            and not isinstance(product_id, bool)
            and product_id not in product_ids
        ):
            product_ids.append(product_id)
    return product_ids


def get_comparison_groups(request):
    # Group selected products by category so unrelated products are not compared.
    product_ids = get_comparison_ids(request)
    products = Product.objects.filter(
        pk__in=product_ids,
    ).select_related('category').prefetch_related('specs', 'images')
    products_by_id = {product.pk: product for product in products}

    groups_by_category = {}
    for product_id in product_ids:
        product = products_by_id.get(product_id)
        if not product:
            continue

        group = groups_by_category.setdefault(
            product.category_id,
            {
                'category': product.category,
                'products': [],
            },
        )
        group['products'].append(product)

    return list(groups_by_category.values())
