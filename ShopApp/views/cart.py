from decimal import Decimal

from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from ..cart import SessionCart
from ..models import Product


def find_cart_target(item_key):
    if str(item_key).isdigit():
        return get_object_or_404(Product, id=int(item_key))
    return str(item_key)


def cart_add(request, product_id):
    if request.method != 'POST':
        return redirect('product_detail', pk=product_id)
    product = get_object_or_404(
        Product, id=product_id, is_available=True, stock__gt=0)
    SessionCart(request).add(product=product, quantity=1)
    return redirect('cart_detail')


@require_POST
def cart_set_quantity(request, item_key):
    target = find_cart_target(item_key)
    try:
        quantity = int(request.POST.get('quantity', 1))
    except (TypeError, ValueError):
        return redirect('cart_detail')
    SessionCart(request).set_quantity(target, quantity)
    return redirect('cart_detail')


@require_POST
def cart_remove(request, item_key):
    SessionCart(request).remove(find_cart_target(item_key))
    return redirect('cart_detail')


def cart_detail(request):
    return render(request, 'ShopApp/cart_detail.html', {'cart': SessionCart(request)})


def cart_json(request):
    cart = SessionCart(request)
    items = [
        {
            'key': item['item_key'],
            'name': item['product'].name,
            'quantity': item['quantity'],
            'total': str(item['total_price']),
            'is_build': item['is_build'],
            'components': item.get('components', []),
        }
        for item in cart
    ]
    return JsonResponse({
        'items': items,
        'count': len(cart),
        'total': str(cart.get_total_price()),
    })


def get_cart_items(request):
    """
    Convert session cart data into products and a total.

    Expand custom PC builds into their component products for checkout.
    """
    cart = request.session.get('cart', {})
    quantities = {}
    products = {}

    def add_product(product_id, quantity):
        if product_id not in products:
            product = Product.objects.filter(
                pk=product_id, is_available=True).first()
            if not product:
                return
            products[product_id] = product
        quantities[product_id] = quantities.get(product_id, 0) + quantity

    for key, raw_item in cart.items():
        if isinstance(raw_item, dict) and raw_item.get('type') == 'pc_build':
            build_quantity = int(raw_item.get('quantity', 1))
            for component in raw_item.get('components', []):
                try:
                    add_product(int(component['id']), build_quantity)
                except (KeyError, TypeError, ValueError):
                    continue
            continue

        try:
            product_id = int(key)
            quantity = int(raw_item.get('quantity', 0)) if isinstance(
                raw_item, dict) else int(raw_item)
        except (TypeError, ValueError):
            continue
        if quantity >= 1:
            add_product(product_id, quantity)

    items = []
    total_price = Decimal('0.00')
    # Checkout needs individual products to validate stock and create order lines.
    for product_id, quantity in quantities.items():
        product = products[product_id]
        subtotal = product.price * quantity
        total_price += subtotal
        items.append(
            {'product': product, 'quantity': quantity, 'subtotal': subtotal})
    return items, total_price
