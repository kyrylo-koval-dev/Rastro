from decimal import Decimal
from django.test import TestCase
from django.urls import reverse
from ..comparison import comparison_best_indexes
from ..models import Category, Product, ProductSpec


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
