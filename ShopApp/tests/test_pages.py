from django.conf import settings
from django.core.cache import cache
from django.test import Client
from django.test import TestCase
from django.urls import reverse
from django.utils.translation import override
from ..forms import ShippingAddressForm
from ..models import Category, Product, ShippingAddress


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
