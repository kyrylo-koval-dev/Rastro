from io import BytesIO
from urllib.parse import quote

import requests
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from PIL import Image, ImageDraw, ImageFont

from ShopApp.models import Product, ProductImage


# Management command that loads real photos or generates a local fallback image.
class Command(BaseCommand):
    help = 'Download product photos from Wikimedia Commons.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--replace',
            action='store_true',
            help='Replace existing product images.',
        )

    def handle(self, *args, **options):
        replace = options['replace']
        loaded = 0
        fallback = 0

        for product in Product.objects.select_related('category').all():
            existing = product.images.first()
            if existing and not replace:
                continue

            if replace:
                for image in product.images.all():
                    if image.image:
                        image.image.delete(save=False)
                    image.delete()

            image_bytes = self.find_product_photo(product)
            if image_bytes is None:
                image_bytes = self.create_fallback_image(product)
                fallback += 1
                self.stdout.write(
                    self.style.WARNING(f'Fallback used: {product.name}')
                )
            else:
                loaded += 1

            filename = f'{product.slug or product.pk}.jpg'
            ProductImage.objects.create(
                product=product,
                is_main=True,
                image=ContentFile(image_bytes, name=filename),
            )

        self.stdout.write(
            self.style.SUCCESS(
                f'Loaded {loaded} photos and created {fallback} fallback images.'
            )
        )

    def find_product_photo(self, product):
        exact_names = {
            'dbrand Killswitch Case': 'Nintendo Switch protective case',
            'Luigis Mansion 3': 'Luigi Mansion 3',
            'Hollow Knight Physical Edition': 'Hollow Knight',
            'Project Zomboid Steam Key': 'Project Zomboid',
            'STALKER 2 Heart of Chornobyl Steam': 'STALKER 2',
            'Minecraft Java and Bedrock Edition': 'Minecraft',
            'Cyberpunk 2077 Ultimate Edition': 'Cyberpunk 2077',
        }

        search_name = exact_names.get(product.name, product.name)
        exact_url = (
            'https://commons.wikimedia.org/w/api.php'
            '?action=query&generator=search&gsrsearch='
            f'{quote(search_name)}&gsrnamespace=6&gsrlimit=8'
            '&prop=imageinfo&iiprop=url&iiurlwidth=900'
            '&format=json'
        )

        try:
            response = requests.get(
                exact_url,
                timeout=15,
                headers={'User-Agent': 'RastroDjangoShop/1.0'},
            )
            response.raise_for_status()
            pages = response.json().get('query', {}).get('pages', {})

            for page in pages.values():
                title = page.get('title', '').lower()
                if any(token in title for token in ('webm', '.mp4', '.gif', '.svg')):
                    continue
                image_info = page.get('imageinfo', [{}])[0]
                image_url = image_info.get('thumburl') or image_info.get('url')
                if not image_url:
                    continue

                image_response = requests.get(
                    image_url,
                    timeout=15,
                    headers={'User-Agent': 'RastroDjangoShop/1.0'},
                )
                image_response.raise_for_status()
                image = Image.open(BytesIO(image_response.content)).convert('RGB')
                output = BytesIO()
                image.save(output, format='JPEG', quality=90)
                return output.getvalue()
        except (requests.RequestException, OSError, ValueError):
            pass

        category_photos = {
            'PlayStation': 'https://images.unsplash.com/photo-1606144042614-b2417e99c4e3',
            'Nintendo': 'https://images.unsplash.com/photo-1592840496694-26d035b9c2d7',
            'Handheld PCs': 'https://images.unsplash.com/photo-1593642632823-8f785ba67e45',
            'Controllers': 'https://images.unsplash.com/photo-1493711662062-fa541adb3fc8',
            'Headsets': 'https://images.unsplash.com/photo-1599669454699-248893623440',
            'Cases & Protection': 'https://images.unsplash.com/photo-1605901309584-818e25960a8f',
            'PS5 Games': 'https://images.unsplash.com/photo-1606144042614-b2417e99c4e3',
            'Switch Games': 'https://images.unsplash.com/photo-1592840496694-26d035b9c2d7',
            'PC Keys': 'https://images.unsplash.com/photo-1542751371-adc38448a05e',
        }
        category_url = category_photos.get(product.category.name)
        if category_url:
            try:
                response = requests.get(
                    f'{category_url}?auto=format&fit=crop&w=900&h=900&q=88',
                    timeout=15,
                    headers={'User-Agent': 'RastroDjangoShop/1.0'},
                )
                response.raise_for_status()
                image = Image.open(BytesIO(response.content)).convert('RGB')
                output = BytesIO()
                image.save(output, format='JPEG', quality=88)
                return output.getvalue()
            except (requests.RequestException, OSError, ValueError):
                pass

        query = quote(f'{product.name} {product.category.name}')
        url = (
            'https://commons.wikimedia.org/w/api.php'
            '?action=query&generator=search&gsrsearch=file:'
            f'{query}&gsrnamespace=6&gsrlimit=3'
            '&prop=imageinfo&iiprop=url&iiurlwidth=900'
            '&format=json'
        )

        try:
            response = requests.get(
                url,
                timeout=12,
                headers={'User-Agent': 'RastroDjangoShop/1.0'},
            )
            response.raise_for_status()
            pages = response.json().get('query', {}).get('pages', {})

            for page in pages.values():
                image_info = page.get('imageinfo', [{}])[0]
                image_url = image_info.get('thumburl') or image_info.get('url')
                if not image_url:
                    continue

                image_response = requests.get(image_url, timeout=12)
                image_response.raise_for_status()
                if not image_response.content:
                    continue

                image = Image.open(BytesIO(image_response.content)).convert('RGB')
                output = BytesIO()
                image.save(output, format='JPEG', quality=88)
                return output.getvalue()
        except (requests.RequestException, OSError, ValueError):
            pass

        return None

    def create_fallback_image(self, product):
        width, height = 900, 900
        background = (22, 18, 32)
        accent = (255, 87, 154)
        cyan = (102, 228, 213)

        image = Image.new('RGB', (width, height), background)
        draw = ImageDraw.Draw(image)

        draw.ellipse((-180, -180, 520, 520), fill=(72, 34, 74))
        draw.ellipse((520, 420, 1120, 1020), fill=(27, 72, 78))
        draw.rounded_rectangle((120, 210, 780, 690), radius=48, fill=(31, 25, 43), outline=accent, width=8)

        try:
            font = ImageFont.truetype('arial.ttf', 52)
            small_font = ImageFont.truetype('arial.ttf', 26)
        except OSError:
            font = ImageFont.load_default()
            small_font = ImageFont.load_default()

        category = product.category.name.upper()
        draw.text((170, 270), category, fill=cyan, font=small_font)

        words = product.name.split()
        lines = []
        current = ''
        for word in words:
            candidate = f'{current} {word}'.strip()
            if len(candidate) > 24:
                lines.append(current)
                current = word
            else:
                current = candidate
        if current:
            lines.append(current)

        y = 355
        for line in lines[:4]:
            draw.text((170, y), line, fill=(248, 242, 241), font=font)
            y += 72

        draw.text((170, 735), 'RASTRO SELECTION', fill=accent, font=small_font)

        output = BytesIO()
        image.save(output, format='JPEG', quality=90)
        return output.getvalue()
