from decimal import Decimal
from django.test import TestCase
from django.urls import reverse
from django.contrib.auth.models import User
from ..models import Category, Order, OrderItem, Product, UserProfile


class UserProfileTests(TestCase):
    def test_profile_is_created_automatically(self):
        user = User.objects.create_user(
            username='profile-user',
            email='profile@example.com',
            password='test-password',
        )
        self.assertTrue(hasattr(user, 'profile'))

    def test_profile_requires_login(self):
        response = self.client.get(reverse('profile'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

    def test_profile_edit_page_requires_login_and_renders(self):
        response = self.client.get(reverse('profile_edit'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

        user = User.objects.create_user(
            username='profile-editor',
            email='old@example.com',
            password='test-password',
        )
        self.client.force_login(user)
        response = self.client.get(reverse('profile_edit'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Save profile')

    def test_delivery_address_can_be_saved_from_profile(self):
        user = User.objects.create_user(
            username='shipping-editor',
            password='test-password',
        )
        self.client.force_login(user)

        response = self.client.post(reverse('profile_shipping'), {
            'shipping_full_name': 'Profile Buyer',
            'shipping_phone': '123456789',
            'shipping_city': 'Profile City',
            'shipping_postal_code': '',
            'shipping_address': '12 Profile Street',
        })

        self.assertRedirects(response, reverse('profile'))
        user.profile.refresh_from_db()
        self.assertEqual(user.profile.shipping_full_name, 'Profile Buyer')
        self.assertEqual(user.profile.shipping_address, '12 Profile Street')

    def test_registered_user_can_open_profile(self):
        user = User.objects.create_user(
            username='profile-owner',
            password='test-password',
        )
        self.client.force_login(user)
        response = self.client.get(reverse('profile'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'profile-owner')
        self.assertContains(response, 'No orders yet')

    def test_profile_shows_only_the_current_users_order_history(self):
        user = User.objects.create_user(
            username='order-owner',
            password='test-password',
        )
        another_user = User.objects.create_user(
            username='another-order-owner',
            password='test-password',
        )
        category = Category.objects.create(name='Profile Order Category')
        product = Product.objects.create(
            category=category,
            name='Profile Order Product',
            price=Decimal('39.99'),
        )
        order = Order.objects.create(user=user, total_price=Decimal('39.99'))
        OrderItem.objects.create(
            order=order,
            product=product,
            quantity=1,
            price=Decimal('39.99'),
        )
        another_order = Order.objects.create(
            user=another_user,
            total_price=Decimal('39.99'),
        )

        self.client.force_login(user)
        response = self.client.get(reverse('profile'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'Order #{order.pk}')
        self.assertContains(response, product.name)
        self.assertContains(response, '$39.99')
        self.assertNotContains(response, f'Order #{another_order.pk}')

    def test_existing_user_gets_profile_on_profile_visit(self):
        user = User.objects.create_user(
            username='existing-user',
            password='test-password',
        )
        UserProfile.objects.filter(user=user).delete()
        self.client.force_login(user)

        response = self.client.get(reverse('profile'))

        self.assertEqual(response.status_code, 200)
        self.assertTrue(hasattr(User.objects.get(pk=user.pk), 'profile'))
