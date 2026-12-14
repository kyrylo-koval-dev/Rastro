
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from .models import Product


class SessionCart:
    """
    Handles the shopping cart using Django sessions.
    Stores products and custom PC builds until checkout.
    """

    def __init__(self, request):
        self.session = request.session

        if 'cart' not in self.session:
            self.session['cart'] = {}

        self.cart = self.session['cart']

    def add(self, product, quantity=1):
        """
        Adds a product to the cart.
        The quantity cannot be higher than the available stock.
        """

        product_id = str(product.id)
        quantity = max(1, int(quantity))

        if product_id not in self.cart:
            self.cart[product_id] = {
                'quantity': 0,
                'price': str(product.price)
            }

        new_quantity = self.cart[product_id]['quantity'] + quantity

        if new_quantity > product.stock:
            new_quantity = product.stock

        self.cart[product_id]['quantity'] = new_quantity
        self.session.modified = True

    def add_build(self, name, components):
        """
        Adds a complete PC build as one item in the cart.
        The selected components are saved with their IDs and prices.
        """

        if not components:
            return None

        build_id = f"build-{uuid4().hex}"

        # Keep the component details with the build for display in the cart.
        total_price = Decimal('0.00')

        for product in components:
            total_price += product.price

        self.cart[build_id] = {
            'type': 'pc_build',
            'name': name,
            'quantity': 1,
            'price': str(total_price),
            'components': []
        }

        for product in components:
            self.cart[build_id]['components'].append({
                'id': product.pk,
                'name': product.name,
                'price': str(product.price)
            })

        self.session.modified = True

        return build_id

    def set_quantity(self, product, quantity):
        """
        Changes the quantity of an existing product.
        Removes the product if the quantity is below one.
        """

        if hasattr(product, 'id'):
            product_id = str(product.id)
        else:
            product_id = str(product)

        quantity = int(quantity)

        if product_id not in self.cart:
            return

        if quantity < 1:
            del self.cart[product_id]
            self.session.modified = True
            return

        if quantity > product.stock:
            quantity = product.stock

        self.cart[product_id]['quantity'] = quantity
        self.session.modified = True

    def remove(self, product):
        """
        Removes a product or build from the cart.
        """

        if hasattr(product, 'id'):
            product_id = str(product.id)
        else:
            product_id = str(product)

        if product_id in self.cart:
            del self.cart[product_id]
            self.session.modified = True

    def __iter__(self):
        """
        Allows the cart to be used in a for loop.
        Returns normal products and custom PC builds.
        """

        product_ids = []

        for key in self.cart:
            if str(key).isdigit():
                product_ids.append(int(key))

        products = Product.objects.filter(id__in=product_ids)

        # Resolve IDs against current products so removed items disappear and prices stay current.
        for product in products:
            product_id = str(product.id)
            item = self.cart[product_id].copy()

            item['product'] = product
            item['item_key'] = product_id
            item['price'] = str(product.price)
            item['total_price'] = product.price * item['quantity']
            item['is_build'] = False

            yield item

        for key, item in self.cart.items():

            if not isinstance(item, dict):
                continue

            if item.get('type') != 'pc_build':
                continue

            quantity = int(item.get('quantity', 1))
            price = Decimal(str(item.get('price', '0')))

            product = SimpleNamespace(
                id=key,
                name=item.get('name', 'Custom PC Build'),
                stock=99
            )

            yield {
                'product': product,
                'item_key': key,
                'quantity': quantity,
                'price': str(price),
                'total_price': price * quantity,
                'is_build': True,
                'components': item.get('components', [])
            }

    def __len__(self):
        """
        Returns the number of items in the cart.
        """

        return len(self.cart)

    def get_total_price(self):
        """
        Calculates the total price of all cart items.
        """

        total = Decimal('0.00')

        product_ids = []

        for key in self.cart:
            if str(key).isdigit():
                product_ids.append(int(key))

        products = Product.objects.filter(id__in=product_ids)

        for product in products:
            product_id = str(product.id)
            quantity = self.cart[product_id]['quantity']

            total += product.price * quantity

        for item in self.cart.values():

            if not isinstance(item, dict):
                continue

            if item.get('type') == 'pc_build':
                quantity = int(item.get('quantity', 1))
                price = Decimal(str(item.get('price', '0')))

                total += price * quantity

        return total
