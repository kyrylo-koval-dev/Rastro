from django.shortcuts import render

from ..models import Product


def contact(request):
    return render(request, 'ShopApp/contact.html')


def index(request):
    featured_products = (
        Product.objects.filter(
            is_available=True, stock__gt=0, is_featured=True)
        .select_related('category')
        .order_by('-created_at')[:6]
    )
    return render(request, 'ShopApp/index.html', {'featured_products': featured_products})
