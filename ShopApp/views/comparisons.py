from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from ..comparison import (
    build_comparison_row,
    get_comparison_groups,
    get_comparison_ids,
)
from ..context_processors import get_category_name, get_translation
from ..models import Category, Product

MAX_COMPARE_PRODUCTS = 4


MAX_COMPARE_PRODUCTS = 4


def comparison_redirect(request):
    next_url = request.POST.get('next', '')
    # Only redirect to a same-site URL to prevent open redirects.
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect('compare_products')


def compare_products(request):
    groups = get_comparison_groups(request)
    for group in groups:
        group['category_name'] = get_category_name(request, group['category'])

    valid_ids = [
        product.pk for group in groups for product in group['products']]
    if valid_ids != get_comparison_ids(request):
        request.session['product_comparison'] = valid_ids
        request.session.modified = True

    return render(request, 'ShopApp/compare_products.html', {'comparison_groups': groups})


def compare_category(request, category_slug):
    category = get_object_or_404(Category, slug=category_slug)
    category.localized_name = get_category_name(request, category)

    groups = get_comparison_groups(request)
    group = next((g for g in groups if g['category'].pk == category.pk), None)
    products = group['products'] if group else []

    rows = [
        build_comparison_row(
            get_translation(request, 'category'),
            [get_category_name(request, p.category) for p in products],
            category_slug=category.slug,
        ),
        build_comparison_row(
            get_translation(request, 'price'),
            [p.price for p in products],
            category_slug=category.slug,
            rule='lower',
        ),
        build_comparison_row(
            get_translation(request, 'stock'),
            [p.stock for p in products],
            category_slug=category.slug,
            rule='availability',
        ),
    ]

    spec_values = {p.pk: {s.name: s.value for s in p.specs.all()}
                   for p in products}
    spec_names = sorted(
        {s.name for p in products for s in p.specs.all()}, key=str.casefold)
    for spec_name in spec_names:
        rows.append(build_comparison_row(
            spec_name,
            [spec_values[p.pk].get(spec_name, '—') for p in products],
            spec_name=spec_name,
            category_slug=category.slug,
        ))

    return render(request, 'ShopApp/compare_products.html', {
        'selected_category': category,
        'products': products,
        'comparison_rows': rows,
        'comparison_limit': MAX_COMPARE_PRODUCTS,
    })


@require_POST
def compare_add(request, product_id):
    product = get_object_or_404(Product, pk=product_id, is_available=True)
    comparison_ids = get_comparison_ids(request)

    if product.pk in comparison_ids:
        messages.info(request, get_translation(request, 'comparison_exists'))
        return comparison_redirect(request)

    groups = get_comparison_groups(request)
    same_category = next(
        (g for g in groups if g['category'].pk == product.category_id), None)
    if same_category and len(same_category['products']) >= MAX_COMPARE_PRODUCTS:
        messages.warning(request, get_translation(request, 'comparison_limit'))
        return comparison_redirect(request)

    comparison_ids.append(product.pk)
    request.session['product_comparison'] = comparison_ids
    request.session.modified = True
    messages.success(request, get_translation(request, 'comparison_added'))
    return comparison_redirect(request)


@require_POST
def compare_remove(request, product_id):
    comparison_ids = get_comparison_ids(request)
    request.session['product_comparison'] = [
        i for i in comparison_ids if i != product_id]
    request.session.modified = True
    return comparison_redirect(request)


@require_POST
def compare_clear(request):
    request.session.pop('product_comparison', None)
    request.session.modified = True
    return comparison_redirect(request)
