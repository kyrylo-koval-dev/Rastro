from unittest.mock import Mock, patch
import requests
from django.conf import settings
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.contrib.auth.models import User
from ..models import Category, Product, ProductReview


class ProductReviewTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name='Review Hardware')
        self.product = Product.objects.create(
            category=self.category,
            name='Review Test Product',
            price='49.99',
            stock=3,
        )
        self.review_url = reverse('product_detail', args=[self.product.pk])

    def test_anonymous_user_cannot_submit_a_review(self):
        response = self.client.post(self.review_url, {
            'rating': '5',
            'comment': 'A great product.',
        })

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)
        self.assertFalse(ProductReview.objects.exists())

    def test_signed_in_user_can_create_and_update_one_review_per_product(self):
        user = User.objects.create_user(
            username='reviewer',
            password='test-password',
        )
        self.client.force_login(user)

        first_response = self.client.post(self.review_url, {
            'rating': '5',
            'comment': 'A great product.',
        })
        self.assertRedirects(
            first_response,
            f'{self.review_url}#reviews',
        )

        update_response = self.client.post(self.review_url, {
            'rating': '2',
            'comment': 'Updated after more use.',
        })
        self.assertRedirects(
            update_response,
            f'{self.review_url}#reviews',
        )

        self.assertEqual(ProductReview.objects.count(), 1)
        review = ProductReview.objects.get()
        self.assertEqual(review.user, user)
        self.assertEqual(review.product, self.product)
        self.assertEqual(review.rating, 2)
        self.assertEqual(review.comment, 'Updated after more use.')

        detail_response = self.client.get(self.review_url)
        self.assertContains(detail_response, 'Updated after more use.')
        self.assertContains(detail_response, '2.0 / 5')

    def test_invalid_rating_does_not_create_a_review(self):
        user = User.objects.create_user(
            username='invalid-reviewer',
            password='test-password',
        )
        self.client.force_login(user)

        response = self.client.post(self.review_url, {
            'rating': '6',
            'comment': 'A great product.',
        })

        self.assertEqual(response.status_code, 200)
        self.assertFalse(ProductReview.objects.exists())
        self.assertContains(response, 'Select a valid choice')

    def test_product_catalog_displays_average_rating_and_review_count(self):
        user = User.objects.create_user(
            username='catalog-reviewer',
            password='test-password',
        )
        ProductReview.objects.create(
            product=self.product,
            user=user,
            rating=4,
            comment='Works well.',
        )

        response = self.client.get(reverse('product_list'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="product-rating"')
        self.assertContains(response, '4.0')
        self.assertContains(response, '(1)')

    def test_sample_review_command_is_repeatable_and_keeps_real_reviews(self):
        user = User.objects.create_user(
            username='real-reviewer',
            password='test-password',
        )
        ProductReview.objects.create(
            product=self.product,
            user=user,
            rating=5,
            comment='Real customer feedback.',
        )

        call_command('load_sample_reviews', verbosity=0)

        self.assertEqual(self.product.reviews.count(), 6)
        self.assertEqual(
            self.product.reviews.filter(is_sample=True).count(),
            5,
        )
        sample_reviews = self.product.reviews.filter(is_sample=True)
        self.assertSetEqual(
            set(sample_reviews.values_list('rating', flat=True)),
            {1, 2, 3, 4, 5},
        )
        self.assertSetEqual(
            set(sample_reviews.values_list('user__username', flat=True)),
            {
                'rastro_sample_en',
                'rastro_sample_uk',
                'rastro_sample_fr',
                'rastro_sample_de',
                'rastro_sample_es',
            },
        )
        self.assertTrue(
            self.product.reviews.filter(
                user=user,
                is_sample=False,
                comment='Real customer feedback.',
            ).exists()
        )
        self.assertContains(
            self.client.get(self.review_url),
            'class="sample-review-badge"',
        )

        call_command('load_sample_reviews', verbosity=0)

        self.assertEqual(self.product.reviews.count(), 6)


class ProductReviewTranslationTests(TestCase):
    def setUp(self):
        cache.clear()
        category = Category.objects.create(name='Translation Hardware')
        product = Product.objects.create(
            category=category,
            name='Translation Test Product',
            price='19.99',
        )
        user = User.objects.create_user(
            username='translation-reviewer',
            password='test-password',
        )
        self.review = ProductReview.objects.create(
            product=product,
            user=user,
            rating=4,
            comment='A useful product.',
        )
        self.url = reverse(
            'translate_product_review',
            args=[self.review.pk],
        )

    def test_translation_button_is_rendered_when_api_key_is_configured(self):
        detail_url = reverse(
            'product_detail',
            args=[self.review.product_id],
        )

        with override_settings(GOOGLE_TRANSLATE_API_KEY='test-key'):
            response = self.client.get(detail_url)

        self.assertContains(response, 'review-translation-form')
        self.assertContains(response, 'class="review-translation-notice"')

    def test_page_explains_when_translation_key_is_missing(self):
        detail_url = reverse(
            'product_detail',
            args=[self.review.product_id],
        )

        with override_settings(GOOGLE_TRANSLATE_API_KEY=''):
            response = self.client.get(detail_url)

        self.assertContains(response, 'Review translation is not configured.')
        self.assertNotContains(
            response,
            'class="review-translation-form"',
        )

    def test_translation_uses_selected_language_and_caches_result(self):
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = 'fr'
        google_response = Mock()
        google_response.json.return_value = {
            'data': {'translations': [{'translatedText': 'Un produit utile.'}]},
        }

        with (
            override_settings(GOOGLE_TRANSLATE_API_KEY='test-key'),
            patch(
                'ShopApp.views.requests.post',
                return_value=google_response,
            ) as google_translate,
        ):
            first_response = self.client.post(self.url)
            second_response = self.client.post(self.url)

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(
            first_response.json(),
            {'translated_text': 'Un produit utile.'},
        )
        self.assertEqual(second_response.status_code, 200)
        self.assertEqual(google_translate.call_count, 1)
        self.assertEqual(
            google_translate.call_args.kwargs['json'],
            {
                'q': 'A useful product.',
                'target': 'fr',
                'format': 'text',
            },
        )

    def test_translation_requires_api_key_and_reports_provider_failure(self):
        with override_settings(GOOGLE_TRANSLATE_API_KEY=''):
            unavailable_response = self.client.post(self.url)
        self.assertEqual(unavailable_response.status_code, 503)

        with self.assertLogs('ShopApp.views', level='ERROR'):
            with (
                override_settings(GOOGLE_TRANSLATE_API_KEY='test-key'),
                patch(
                    'ShopApp.views.requests.post',
                    side_effect=requests.Timeout,
                ),
            ):
                failed_response = self.client.post(self.url)

        self.assertEqual(failed_response.status_code, 502)
        self.assertIn('error', failed_response.json())
