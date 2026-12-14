from decimal import Decimal
from django.test import TestCase
from django.urls import reverse
from ..models import Category, Product, ProductSpec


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
