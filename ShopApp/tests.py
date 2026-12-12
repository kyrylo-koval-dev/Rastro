from decimal import Decimal

from django.conf import settings
from django.core.cache import cache
from django.test import Client
from django.test import TestCase
from django.urls import reverse
from django.contrib.auth.models import User
from django.utils.translation import override

# Tests cover form processing, page rendering, cart behavior, checkout, and localization.
from .comparison import comparison_best_indexes
from .forms import ShippingAddressForm
from .models import (
    Category,
    Order,
    OrderItem,
    Product,
    ProductSpec,
    ShippingAddress,
    UserProfile,
)


class ShippingAddressTests(TestCase):
    def test_phone_validation_message_is_localized(self):
        localized_messages = (
            ('en', 'Enter a valid phone number.'),
            ('uk', 'Введіть коректний номер телефону.'),
            ('fr', 'Saisissez un numéro de téléphone valide.'),
            ('de', 'Geben Sie eine gültige Telefonnummer ein.'),
            ('es', 'Introduce un número de teléfono válido.'),
        )
        data = {
            'full_name': 'Test User',
            'phone': 'not-a-phone',
            'city': 'Test City',
            'postal_code': '',
            'address': 'Test Address',
        }

        for language, expected_message in localized_messages:
            with override(language):
                form = ShippingAddressForm(data=data)

                self.assertFalse(form.is_valid())
                self.assertEqual(form.errors['phone'][0], expected_message)

    def test_shipping_address_management_requires_login(self):
        response = self.client.post(reverse('shipping_form'), {
            'full_name': 'Test User',
            'phone': '123456789',
            'city': 'Test City',
            'address': 'Test Address',
        })

        self.assertRedirects(
            response,
            reverse('profile_shipping'),
            fetch_redirect_response=False,
        )
        protected_response = self.client.get(reverse('profile_shipping'))
        self.assertRedirects(
            protected_response,
            f'{reverse("login")}?next={reverse("profile_shipping")}',
            fetch_redirect_response=False,
        )
        self.assertFalse(ShippingAddress.objects.exists())


class PageTests(TestCase):
    def setUp(self):
        cache.clear()

    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(name='Consoles')
        cls.product = Product.objects.create(
            category=cls.category,
            name='Test Console',
            description='Test description',
            price='299.99',
            stock=5,
        )

    def test_home_page_is_rendered(self):
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Games, consoles, accessories')
        self.assertContains(response, reverse('product_list'))
        self.assertNotContains(response, 'Test Console')

    def test_document_titles_put_the_site_name_before_the_page_name(self):
        pages = (
            (reverse('home'), 'Rastro — Home'),
            (reverse('product_list'), 'Rastro — Products'),
            (
                reverse('product_detail', args=[self.product.pk]),
                'Rastro — Test Console',
            ),
        )
        for url, title in pages:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, f'<title>{title}</title>')

    def test_language_switch_sets_cookie(self):
        available_languages = dict(settings.LANGUAGES)
        self.assertNotIn('ru', available_languages)
        self.assertIn('uk', available_languages)
        self.assertIn('fr', available_languages)
        self.assertIn('de', available_languages)
        self.assertIn('es', available_languages)

        response = self.client.post(
            reverse('set_language'),
            {'language': 'fr', 'next': reverse('home')},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.cookies[settings.LANGUAGE_COOKIE_NAME].value,
            'fr',
        )

        uk_response = self.client.post(
            reverse('set_language'),
            {'language': 'uk', 'next': reverse('home')},
        )
        home_response = self.client.get(reverse('home'))
        self.assertEqual(uk_response.status_code, 302)
        self.assertContains(home_response, 'Головна')
        self.assertContains(home_response, 'Продукти')

        spanish_response = self.client.post(
            reverse('set_language'),
            {'language': 'es', 'next': reverse('home')},
        )
        spanish_home = self.client.get(reverse('home'))
        self.assertEqual(spanish_response.status_code, 302)
        self.assertContains(spanish_home, 'Inicio')
        self.assertContains(spanish_home, 'Productos')

    def test_product_list_is_rendered(self):
        response = self.client.get(reverse('product_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Test Console')
        self.assertContains(response, 'Consoles')

    def test_contact_page_shows_demo_contacts_and_footer_links(self):
        localized_contacts = (
            ('en', 'Contact Rastro', '123 Example Street, Demo City'),
            ('uk', 'Контакти Rastro', 'вул. Прикладна, 123, м. Демоград'),
            ('fr', 'Contacter Rastro', '123 rue Exemple, Ville Démo'),
            ('de', 'Rastro kontaktieren', 'Beispielstraße 123, Demo-Stadt'),
            ('es', 'Contacta con Rastro', 'Calle Ejemplo 123, Ciudad Demo'),
        )
        for language, title, address in localized_contacts:
            self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = language
            response = self.client.get(reverse('contact'))

            self.assertEqual(response.status_code, 200)
            self.assertContains(response, title)
            self.assertContains(response, 'tel:+12025550147')
            self.assertContains(response, 'support@example.com')
            self.assertContains(response, address)
            self.assertContains(response, 'Instagram')
            self.assertContains(response, reverse('contact'))

    def test_product_list_cache_varies_by_session_cookie(self):
        cache.clear()
        client_with_history = Client()
        history_session = client_with_history.session
        history_session['recently_viewed'] = [self.product.pk]
        history_session.save()
        client_with_history.cookies[settings.SESSION_COOKIE_NAME] = (
            history_session.session_key
        )

        history_response = client_with_history.get(reverse('product_list'))

        self.assertIn('Cookie', history_response.headers.get('Vary', ''))
        self.assertIn(
            'max-age=120',
            history_response.headers.get('Cache-Control', ''),
        )
        self.assertIn(
            'no-cache',
            history_response.headers.get('Cache-Control', ''),
        )
        self.assertContains(history_response, 'Recently viewed')

        client_without_history = Client()
        empty_session = client_without_history.session
        empty_session['recently_viewed'] = []
        empty_session.save()
        client_without_history.cookies[settings.SESSION_COOKIE_NAME] = (
            empty_session.session_key
        )

        empty_response = client_without_history.get(reverse('product_list'))

        self.assertNotContains(empty_response, 'Recently viewed')

    def test_product_list_filters_by_category(self):
        response = self.client.get(
            reverse('product_list'),
            {'category': self.category.slug},
        )
        self.assertContains(response, 'Test Console')

    def test_parent_category_shows_subcategory_products(self):
        games = Category.objects.create(name='Video Games')
        platform_games = Category.objects.create(
            name='PC Games',
            parent=games,
        )
        child_product = Product.objects.create(
            category=platform_games,
            name='A game in a subcategory',
            price='19.99',
            stock=3,
        )

        response = self.client.get(
            reverse('product_list'),
            {'category': games.slug},
        )

        self.assertContains(response, child_product.name)
        self.assertContains(response, 'PC Games')

    def test_catalog_categories_and_pc_builder_are_localized(self):
        category = Category.objects.create(name='Gaming Consoles')
        localized_categories = (
            ('en', 'Gaming Consoles', 'Step 1 of 7: choose Processor.'),
            ('uk', 'Ігрові консолі', 'Крок 1 із 7: виберіть «Процесор».'),
            ('fr', 'Consoles de jeu', 'Étape 1 sur 7 : choisissez « Processeur ».'),
            ('de', 'Spielkonsolen', 'Schritt 1 von 7: Wählen Sie Prozessor.'),
            ('es', 'Consolas de videojuegos', 'Paso 1 de 7: elige Procesador.'),
        )
        for language, category_name, builder_prompt in localized_categories:
            self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = language
            catalog_response = self.client.get(
                reverse('product_list'),
                {'category': category.slug},
            )
            builder_response = self.client.get(
                reverse('pc_builder_step', args=['cpu']),
            )

            self.assertContains(catalog_response, category_name)
            self.assertContains(builder_response, builder_prompt)

    def test_cart_page_is_rendered(self):
        cart_url = reverse('cart_detail')
        empty_response = self.client.get(cart_url)
        self.assertEqual(empty_response.status_code, 200)
        self.assertContains(empty_response, 'class="cart-empty"')

        self.client.post(reverse('cart_add', args=[self.product.pk]))
        response = self.client.get(cart_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="cart-layout"')
        self.assertContains(response, 'class="cart-item"')
        self.assertContains(response, 'cart-quantity-form')
        self.assertContains(response, 'class="cart-summary"')

    def test_product_detail_is_rendered(self):
        response = self.client.get(reverse('product_detail', args=[self.product.id]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Test Console')
        self.assertContains(response, 'class="product-detail-grid"')
        self.assertContains(response, 'class="product-detail-placeholder"')


class ProductComparisonTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name='Comparison Hardware')
        self.first_product = Product.objects.create(
            category=self.category,
            name='First Comparison Product',
            price=Decimal('99.99'),
            stock=5,
        )
        self.second_product = Product.objects.create(
            category=self.category,
            name='Second Comparison Product',
            price=Decimal('129.99'),
            stock=3,
        )
        ProductSpec.objects.create(
            product=self.first_product,
            name='Connection',
            value='USB-C',
        )
        ProductSpec.objects.create(
            product=self.second_product,
            name='Connection',
            value='Bluetooth',
        )
        ProductSpec.objects.create(
            product=self.second_product,
            name='Battery',
            value='20 hours',
        )
        for product in (self.first_product, self.second_product):
            ProductSpec.objects.create(
                product=product,
                name='Ports',
                value='2',
            )
        ProductSpec.objects.create(
            product=self.first_product,
            name='Capacity',
            value='32 GB',
        )
        ProductSpec.objects.create(
            product=self.second_product,
            name='Capacity',
            value='1 TB',
        )
        ProductSpec.objects.create(
            product=self.first_product,
            name='Frequency',
            value='6000 MHz',
        )
        ProductSpec.objects.create(
            product=self.second_product,
            name='Frequency',
            value='6.5 GHz',
        )

    def test_catalog_selection_updates_header_comparison_list(self):
        catalog_url = reverse('product_list')
        response = self.client.get(catalog_url)
        self.assertContains(response, '<button type="button" class="compare-drawer-trigger"')
        self.assertContains(response, 'id="compare-drawer"')

        response = self.client.post(
            reverse('compare_add', args=[self.first_product.pk]),
            {'next': catalog_url},
        )

        self.assertRedirects(response, catalog_url)
        catalog_response = self.client.get(catalog_url)
        self.assertContains(catalog_response, 'Comparison Hardware (1)')
        self.assertNotContains(catalog_response, 'compare-selection-bar')
        self.assertContains(catalog_response, 'Remove from comparison')

    def test_comparison_page_compares_products_and_specs(self):
        self.client.post(
            reverse('compare_add', args=[self.first_product.pk]),
        )
        self.client.post(
            reverse('compare_add', args=[self.second_product.pk]),
        )

        response = self.client.get(
            reverse('compare_category', args=[self.category.slug]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.first_product.name)
        self.assertContains(response, self.second_product.name)
        self.assertContains(response, '99.99')
        self.assertContains(response, 'Bluetooth')
        self.assertContains(response, '20 hours')
        self.assertContains(response, '—')
        self.assertContains(response, 'comparison-row is-same')
        self.assertContains(response, 'Show only differences')
        self.assertContains(response, 'class="comparison-best"')
        self.assertContains(response, 'Best')
        self.assertContains(response, '1 TB')
        self.assertContains(response, '6.5 GHz')

    def test_best_values_use_known_directions_and_normalized_units(self):
        self.assertEqual(
            comparison_best_indexes(
                'Price',
                [Decimal('99.99'), Decimal('129.99')],
                rule='lower',
            ),
            [0],
        )
        self.assertEqual(
            comparison_best_indexes(
                'Price',
                [Decimal('99.99'), Decimal('99.99')],
                rule='lower',
            ),
            [],
        )
        self.assertEqual(
            comparison_best_indexes('Capacity', ['512 GB', '1 TB']),
            [1],
        )
        self.assertEqual(
            comparison_best_indexes('Capacity', ['1 TB', '1000 GB']),
            [],
        )
        self.assertEqual(
            comparison_best_indexes('Frequency', ['6400 MHz', '6.5 GHz']),
            [1],
        )
        self.assertEqual(
            comparison_best_indexes('Noise', ['38 dB', '30 dB']),
            [1],
        )
        self.assertEqual(
            comparison_best_indexes('Socket', ['AM5', 'LGA1700']),
            [],
        )
        self.assertEqual(
            comparison_best_indexes(
                'Stock',
                [3, 10],
                rule='availability',
            ),
            [],
        )
        self.assertEqual(
            comparison_best_indexes(
                'Stock',
                [0, 10],
                rule='availability',
            ),
            [1],
        )

    def test_comparison_lists_are_separated_by_category(self):
        another_category = Category.objects.create(name='Comparison Consoles')
        unrelated_product = Product.objects.create(
            category=another_category,
            name='Unrelated Comparison Product',
            price=Decimal('199.99'),
        )
        self.client.post(
            reverse('compare_add', args=[self.first_product.pk]),
        )
        self.client.post(
            reverse('compare_add', args=[unrelated_product.pk]),
        )

        lists_response = self.client.get(reverse('compare_products'))
        category_response = self.client.get(
            reverse('compare_category', args=[self.category.slug]),
        )

        self.assertContains(lists_response, 'Comparison Hardware (1)')
        self.assertContains(lists_response, 'Comparison Consoles (1)')
        self.assertContains(category_response, self.first_product.name)
        self.assertNotContains(category_response, unrelated_product.name)
        self.assertContains(category_response, 'at least two products')

    def test_comparison_is_limited_to_four_products(self):
        other_products = [
            Product.objects.create(
                category=self.category,
                name=f'Comparison Product {index}',
                price=Decimal('10.00'),
            )
            for index in range(2)
        ]
        session = self.client.session
        session['product_comparison'] = [
            self.first_product.pk,
            self.second_product.pk,
            *[product.pk for product in other_products],
        ]
        session.save()

        fifth_product = Product.objects.create(
            category=self.category,
            name='Fifth Comparison Product',
            price=Decimal('15.00'),
        )
        response = self.client.post(
            reverse('compare_add', args=[fifth_product.pk]),
        )

        self.assertRedirects(response, reverse('compare_products'))
        self.assertEqual(len(self.client.session['product_comparison']), 4)
        self.assertNotIn(
            fifth_product.pk,
            self.client.session['product_comparison'],
        )

    def test_comparison_changes_require_post_and_removal_works(self):
        get_response = self.client.get(
            reverse('compare_add', args=[self.first_product.pk]),
        )
        self.assertEqual(get_response.status_code, 405)

        self.client.post(
            reverse('compare_add', args=[self.first_product.pk]),
        )
        response = self.client.post(
            reverse('compare_remove', args=[self.first_product.pk]),
        )

        self.assertRedirects(response, reverse('compare_products'))
        self.assertEqual(self.client.session.get('product_comparison'), [])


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


class PCBuilderTests(TestCase):
    def create_component(self, slug, name, specs, price='100.00'):
        category, _ = Category.objects.get_or_create(
            slug=slug,
            defaults={'name': slug.upper()},
        )
        product = Product.objects.create(
            category=category,
            name=name,
            price=Decimal(price),
            stock=10,
        )
        for spec_name, spec_value in specs.items():
            ProductSpec.objects.create(
                product=product,
                name=spec_name,
                value=spec_value,
            )
        return product

    def create_compatible_build(self):
        cpu = self.create_component(
            'cpu', 'Test CPU', {'Socket': 'AM5', 'TDP': '120 W'}, '300.00')
        motherboard = self.create_component(
            'motherboard', 'Test Board',
            {'Socket': 'AM5', 'Memory Type': 'DDR5'}, '200.00')
        ram = self.create_component(
            'ram', 'Test RAM', {'Memory Type': 'DDR5'}, '100.00')
        gpu = self.create_component(
            'gpu', 'Test GPU', {'TDP': '220 W', 'Length': '280 mm'}, '500.00')
        storage = self.create_component(
            'storage', 'Test SSD', {'Interface': 'NVMe'}, '80.00')
        psu = self.create_component(
            'psu', 'Test PSU', {'Wattage': '750 W'}, '150.00')
        case = self.create_component(
            'case', 'Test Case', {'GPU Length': '350 mm'}, '120.00')
        return {
            'cpu': cpu.pk,
            'motherboard': motherboard.pk,
            'ram': ram.pk,
            'gpu': gpu.pk,
            'storage': storage.pk,
            'psu': psu.pk,
            'case': case.pk,
        }

    def test_pc_builder_page_renders(self):
        response = self.client.get(
            reverse('pc_builder_step', kwargs={'step_slug': 'cpu'}),
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'PC Builder')

    def test_pc_builder_opens_first_missing_step_and_sorts_products(self):
        self.create_component(
            'cpu', 'Expensive CPU', {'Socket': 'AM5'}, '500.00')
        self.create_component(
            'cpu', 'Cheap CPU', {'Socket': 'AM5'}, '100.00')

        response = self.client.get(
            reverse('pc_builder_step', kwargs={'step_slug': 'cpu'}),
            {'sort': 'price_asc'},
        )

        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertLess(content.find('Cheap CPU'), content.find('Expensive CPU'))
        self.assertContains(response, 'Step 1 of 7')

    def test_pc_builder_selection_moves_to_next_step(self):
        cpu = self.create_component(
            'cpu', 'Test CPU', {'Socket': 'AM5'}, '300.00')

        response = self.client.post(
            reverse('pc_builder_step', kwargs={'step_slug': 'cpu'}),
            {'action': 'select', 'product': cpu.pk},
        )

        self.assertRedirects(
            response,
            reverse('pc_builder_step', kwargs={'step_slug': 'motherboard'}),
            fetch_redirect_response=False,
        )

    def test_pc_builder_rejects_socket_mismatch(self):
        cpu = self.create_component(
            'cpu', 'LGA CPU', {'Socket': 'LGA1700', 'TDP': '125 W'})
        motherboard = self.create_component(
            'motherboard', 'AM5 Board',
            {'Socket': 'AM5', 'Memory Type': 'DDR5'})
        session = self.client.session
        session['pc_builder'] = {
            'cpu': cpu.pk,
            'motherboard': motherboard.pk,
        }
        session.save()

        response = self.client.post(reverse('pc_builder'), {'action': 'add_to_cart'})

        self.assertRedirects(
            response,
            reverse('pc_builder_step', kwargs={'step_slug': 'cpu'}),
            fetch_redirect_response=False,
        )
        self.assertEqual(len(self.client.session.get('cart', {})), 0)
        self.assertIn('pc_builder_errors', self.client.session)

    def test_pc_builder_adds_compatible_build_to_cart(self):
        session = self.client.session
        session['pc_builder'] = self.create_compatible_build()
        session.save()

        response = self.client.post(
            reverse('pc_builder'),
            {'action': 'add_to_cart'},
        )

        self.assertRedirects(
            response,
            reverse('cart_detail'),
            fetch_redirect_response=False,
        )
        self.assertEqual(len(self.client.session['cart']), 1)
        bundle = next(iter(self.client.session['cart'].values()))
        self.assertEqual(bundle['type'], 'pc_build')
        self.assertEqual(len(bundle['components']), 7)
        self.assertEqual(self.client.session['pc_builder'], {})

    def test_custom_build_renders_as_one_cart_item(self):
        build = self.create_compatible_build()
        session = self.client.session
        components = []
        total = Decimal('0.00')
        for product_id in build.values():
            product = Product.objects.get(pk=product_id)
            components.append({
                'id': product.pk,
                'name': product.name,
                'price': str(product.price),
            })
            total += product.price
        session['cart'] = {
            'build-test': {
                'type': 'pc_build',
                'name': 'Custom PC Build',
                'quantity': 1,
                'price': str(total),
                'components': components,
            }
        }
        session.save()

        response = self.client.get(reverse('cart_detail'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Custom PC Build')
        self.assertContains(response, 'Test CPU')
        self.assertContains(response, 'Test Board')
        self.assertEqual(response.content.decode().count('Quantity: 1'), 1)
