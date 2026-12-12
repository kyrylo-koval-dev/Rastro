from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from .models import Product


class SessionCart:
    # The session cart keeps temporary quantities and prices until checkout.
    def __init__(self, request):
        self.session = request.session
        if 'cart' not in self.session:
            self.session['cart'] = {}
        self.cart = self.session['cart']

    def add(self, product, quantity=1):
        # Never add more units than are currently available in stock.
        pid = str(product.id)
        qty = int(quantity)
        if qty < 1:
            qty = 1

        if pid not in self.cart:
            self.cart[pid] = {'quantity': 0, 'price': str(product.price)}

        total_qty = self.cart[pid]['quantity'] + qty
        if total_qty > product.stock:
            total_qty = product.stock

        self.cart[pid]['quantity'] = total_qty
        self.session.modified = True

    def add_build(self, name, components):
        # Store a complete PC build as one cart line while retaining component IDs.
        if not components:
            return None

        key = f"build-{uuid4().hex}"
        total = sum(
            (product.price for product in components),
            Decimal('0.00'),
        )
        self.cart[key] = {
            'type': 'pc_build',
            'name': name,
            'quantity': 1,
            'price': str(total),
            'components': [
                {
                    'id': product.pk,
                    'name': product.name,
                    'price': str(product.price),
                }
                for product in components
            ],
        }
        self.session.modified = True
        return key

    def set_quantity(self, product, quantity):
        # A quantity below one removes the product from the cart.
        pid = str(product.id) if hasattr(product, 'id') else str(product)
        qty = int(quantity)
        if pid not in self.cart:
            return

        if qty < 1:
            del self.cart[pid]
            self.session.modified = True
            return

        if qty > product.stock:
            qty = product.stock
        self.cart[pid]['quantity'] = qty
        self.session.modified = True

    def remove(self, product):
        pid = str(product.id) if hasattr(product, 'id') else str(product)
        if pid in self.cart:
            del self.cart[pid]
            self.session.modified = True

    def __iter__(self):
        # Return fresh product objects so templates use current catalog data.
        normal_ids = [
            int(key)
            for key in self.cart
            if str(key).isdigit()
        ]
        products = Product.objects.filter(id__in=normal_ids)
        for product in products:
            pid = str(product.id)
            item = self.cart[pid].copy()
            item['product'] = product
            item['item_key'] = pid
            item['price'] = str(product.price)
            item['total_price'] = product.price * item['quantity']
            item['is_build'] = False
            yield item

        for key, raw_item in self.cart.items():
            if not isinstance(raw_item, dict) or raw_item.get('type') != 'pc_build':
                continue
            quantity = int(raw_item.get('quantity', 1))
            price = Decimal(str(raw_item.get('price', '0')))
            pseudo_product = SimpleNamespace(
                id=key,
                name=raw_item.get('name', 'Custom PC Build'),
                stock=99,
            )
            yield {
                'product': pseudo_product,
                'item_key': key,
                'quantity': quantity,
                'price': str(price),
                'total_price': price * quantity,
                'is_build': True,
                'components': raw_item.get('components', []),
            }

    def __len__(self):
        return len(self.cart)

    def get_total_price(self):
        # Sum each cart line using the current product price.
        total = Decimal('0.00')
        normal_ids = [
            int(key)
            for key in self.cart
            if str(key).isdigit()
        ]
        products = Product.objects.filter(id__in=normal_ids)
        for product in products:
            pid = str(product.id)
            qty = self.cart[pid]['quantity']
            total = total + product.price * qty
        for raw_item in self.cart.values():
            if isinstance(raw_item, dict) and raw_item.get('type') == 'pc_build':
                qty = int(raw_item.get('quantity', 1))
                total += Decimal(str(raw_item.get('price', '0'))) * qty
        return total
