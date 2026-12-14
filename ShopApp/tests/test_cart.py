from decimal import Decimal
from django.test import TestCase
from django.urls import reverse
from ..models import Category, Product


class CartDrawerTests(TestCase):
    def test_cart_json_returns_items_and_total(self):
        category = Category.objects.create(name='Drawer Test')
        product = Product.objects.create(
            category=category,
            name='Drawer Product',
            price=Decimal('25.50'),
            stock=5,
        )

        session = self.client.session
        session['cart'] = {
            str(product.pk): {
                'quantity': 2,
                'price': '25.50',
            }
        }
        session.save()

        response = self.client.get(reverse('cart_json'))

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['count'], 1)
        self.assertEqual(data['items'][0]['name'], 'Drawer Product')
        self.assertEqual(data['items'][0]['quantity'], 2)
        self.assertEqual(data['total'], '51.00')
