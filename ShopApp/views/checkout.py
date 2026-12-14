from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from ..context_processors import get_translation
from ..forms import ShippingAddressForm
from ..models import Order, OrderItem, Product, ShippingAddress
from .accounts import (
    get_address_from_profile,
    get_profile,
    has_saved_shipping_address,
    save_address_to_profile,
)
from .cart import get_cart_items


def place_order(request, items, total_price, address, profile, save_address):
    """
    Create an order atomically, returning None when stock is insufficient.
    """
    with transaction.atomic():
        locked = []
        for item in items:
            # Lock inventory rows until the transaction finishes to prevent overselling.
            product = Product.objects.select_for_update().filter(
                pk=item['product'].pk,
                is_available=True,
            ).first()
            if not product or product.stock < item['quantity']:
                return None
            locked.append((product, item['quantity']))

        order = Order.objects.create(
            user=request.user if request.user.is_authenticated else None,
            total_price=total_price,
            status='awaiting_payment',
        )

        for product, quantity in locked:
            product.stock -= quantity
            product.save(update_fields=['stock'])
            OrderItem.objects.create(
                order=order,
                product=product,
                quantity=quantity,
                price=product.price,
            )

        if save_address and profile:
            save_address_to_profile(profile, address)

        ShippingAddress.objects.create(
            order=order,
            full_name=address['full_name'],
            phone=address['phone'],
            city=address['city'],
            postal_code=address['postal_code'],
            address=address['address'],
        )
        return order


def checkout(request):
    items, total_price = get_cart_items(request)
    if not items:
        return redirect('cart_detail')

    profile = None
    has_saved_address = False
    if request.user.is_authenticated:
        profile = get_profile(request.user)
        has_saved_address = has_saved_shipping_address(profile)

    form = None
    checkout_error = None

    if request.method == 'POST':
        if has_saved_address:
            address = get_address_from_profile(profile)
            address_is_valid = True
        else:
            form = ShippingAddressForm(request.POST)
            address_is_valid = form.is_valid()
            address = form.cleaned_data if address_is_valid else None

        if address_is_valid:
            order = place_order(
                request, items, total_price, address, profile,
                save_address=not has_saved_address,
            )
            if order:
                request.session['cart'] = {}
                order_ids = request.session.get('successful_order_ids', [])
                order_ids.append(order.pk)
                request.session['successful_order_ids'] = order_ids[-10:]
                request.session.modified = True
                return redirect('order_success', order_id=order.pk)

            checkout_error = get_translation(request, 'checkout_stock_error')
            if form:
                form.add_error(None, checkout_error)

    elif not has_saved_address:
        initial = get_address_from_profile(profile) if profile else {}
        form = ShippingAddressForm(initial=initial)

    return render(request, 'ShopApp/checkout.html', {
        'cart_items': items,
        'total_price': total_price,
        'form': form,
        'has_saved_address': has_saved_address,
        'saved_address': profile if has_saved_address else None,
        'checkout_error': checkout_error,
    })


def order_success(request, order_id):
    if request.user.is_authenticated:
        order = get_object_or_404(Order, pk=order_id, user=request.user)
    else:
        if order_id not in request.session.get('successful_order_ids', []):
            return redirect('cart_detail')
        order = get_object_or_404(Order, pk=order_id)

    return render(request, 'ShopApp/order_success.html', {
        'order': order,
        'order_success_message': get_translation(request, 'order_success_message').format(
            order_id=order.pk,
            total=order.total_price,
        ),
    })
