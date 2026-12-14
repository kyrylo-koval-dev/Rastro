from decimal import Decimal
from django.test import TestCase
from django.urls import reverse
from django.contrib.auth.models import User
from ..models import Category, Order, OrderItem, Product


class CheckoutTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        category = Category.objects.create(name='Accessories')
        cls.product = Product.objects.create(
            category=category,
            name='Wireless Controller',
            price='49.99',
            stock=4,
        )

    def test_cart_contents_are_available_to_guest_checkout(self):
        self.client.post(reverse('cart_add', args=[self.product.pk]))
        cart_response = self.client.get(reverse('cart_detail'))
        self.assertContains(cart_response, reverse('checkout'))

        response = self.client.get(reverse('checkout'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.product.name)
        self.assertContains(response, '49.99')
        self.assertContains(response, 'class="checkout-layout"')
        self.assertContains(response, 'class="checkout-items"')
        self.assertContains(response, 'class="checkout-form"')

    def test_checkout_creates_order_and_clears_cart(self):
        self.client.post(reverse('cart_add', args=[self.product.pk]))

        response = self.client.post(reverse('checkout'), {
            'full_name': 'Test Buyer',
            'phone': '123456789',
            'city': 'Test City',
            'postal_code': '12345',
            'address': '42 Test Street',
        })

        self.assertEqual(response.status_code, 302)
        order = Order.objects.get()
        self.assertEqual(response.url, reverse('order_success', args=[order.pk]))
        self.assertEqual(order.total_price, Decimal('49.99'))
        self.assertEqual(order.items.count(), 1)
        self.assertEqual(order.items.get().product, self.product)
        self.assertEqual(order.items.get().quantity, 1)
        self.assertEqual(order.shipping_address.full_name, 'Test Buyer')
        self.assertEqual(self.client.session.get('cart'), {})
        self.assertEqual(OrderItem.objects.count(), 1)

    def test_saved_profile_address_skips_address_form_until_confirmation(self):
        user = User.objects.create_user(
            username='saved-address-user',
            password='test-password',
        )
        profile = user.profile
        profile.shipping_full_name = 'Saved Buyer'
        profile.shipping_phone = '123456789'
        profile.shipping_city = 'Saved City'
        profile.shipping_postal_code = '54321'
        profile.shipping_address = '17 Saved Street'
        profile.save()
        self.client.force_login(user)
        self.client.post(reverse('cart_add', args=[self.product.pk]))

        page = self.client.get(reverse('checkout'))

        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'Saved Buyer')
        self.assertContains(page, '17 Saved Street')
        self.assertNotContains(page, 'name="full_name"')
        self.assertFalse(Order.objects.exists())

        response = self.client.post(reverse('checkout'))

        self.assertEqual(response.status_code, 302)
        order = Order.objects.get(user=user)
        self.assertEqual(order.shipping_address.full_name, 'Saved Buyer')
        self.assertEqual(order.shipping_address.address, '17 Saved Street')

    def test_new_checkout_address_is_saved_to_profile(self):
        user = User.objects.create_user(
            username='new-address-user',
            password='test-password',
        )
        self.client.force_login(user)
        self.client.post(reverse('cart_add', args=[self.product.pk]))

        response = self.client.post(reverse('checkout'), {
            'full_name': 'New Buyer',
            'phone': '123456789',
            'city': 'New City',
            'postal_code': '12345',
            'address': '42 New Street',
        })

        self.assertEqual(response.status_code, 302)
        user.profile.refresh_from_db()
        self.assertEqual(user.profile.shipping_full_name, 'New Buyer')
        self.assertEqual(user.profile.shipping_address, '42 New Street')

    def test_empty_cart_cannot_start_checkout(self):
        response = self.client.get(reverse('checkout'))

        self.assertRedirects(response, reverse('cart_detail'))

    def test_checkout_reduces_stock_and_sets_order_status(self):
        self.client.post(reverse('cart_add', args=[self.product.pk]))

        response = self.client.post(reverse('checkout'), {
            'full_name': 'Stock Buyer',
            'phone': '123456789',
            'city': 'Test City',
            'postal_code': '12345',
            'address': '42 Stock Street',
        })

        self.assertEqual(response.status_code, 302)
        self.product.refresh_from_db()
        order = Order.objects.get()
        self.assertEqual(self.product.stock, 3)
        self.assertEqual(order.status, Order.Status.AWAITING_PAYMENT)

    def test_cart_add_rejects_get_and_unavailable_products(self):
        get_response = self.client.get(
            reverse('cart_add', args=[self.product.pk]),
        )
        self.assertRedirects(
            get_response,
            reverse('product_detail', args=[self.product.pk]),
        )

        self.product.stock = 0
        self.product.save(update_fields=['stock'])
        post_response = self.client.post(
            reverse('cart_add', args=[self.product.pk]),
        )
        self.assertEqual(post_response.status_code, 404)
        self.assertEqual(self.client.session.get('cart'), {})

    def test_order_success_page_renders(self):
        user = User.objects.create_user(
            username='success-owner',
            password='test-password',
        )
        order = Order.objects.create(
            user=user,
            total_price=Decimal('49.99'),
        )
        self.client.force_login(user)

        response = self.client.get(reverse('order_success', args=[order.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'Order #{order.pk} created')
