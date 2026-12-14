from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ShopApp.models import Product, ProductReview


SAMPLE_REVIEWS = {
    'en': (
        'Good quality and works as expected.',
        'A solid choice. I am happy with this purchase.',
    ),
    'uk': (
        'Гарна якість, товар працює як очікувалося.',
        'Вдалий вибір. Покупкою задоволений.',
    ),
    'fr': (
        'Bonne qualité, le produit fonctionne comme prévu.',
        'Un bon choix. Je suis satisfait de cet achat.',
    ),
    'de': (
        'Gute Qualität und funktioniert wie erwartet.',
        'Eine gute Wahl. Ich bin mit dem Kauf zufrieden.',
    ),
    'es': (
        'Buena calidad y funciona como esperaba.',
        'Una buena elección. Estoy satisfecho con la compra.',
    ),
}


class Command(BaseCommand):
    help = 'Add clearly marked sample reviews to every product.'

    @transaction.atomic
    def handle(self, *args, **options):
        products = Product.objects.order_by('pk')
        if not products.exists():
            self.stdout.write(self.style.WARNING('No products found.'))
            return

        reviewers = {}
        for language in SAMPLE_REVIEWS:
            username = f'rastro_sample_{language}'
            email = f'{username}@example.invalid'
            reviewer, created = User.objects.get_or_create(
                username=username,
                defaults={
                    'email': email,
                    'is_active': False,
                },
            )
            if not created and (
                reviewer.is_active or reviewer.email != email
            ):
                raise CommandError(
                    f'The reserved sample account "{username}" already '
                    'exists with unexpected settings; no reviews were added.'
                )
            if created:
                # Sample accounts must not be usable for interactive sign-in.
                reviewer.set_unusable_password()
                reviewer.save(update_fields=['password'])
            reviewers[language] = reviewer

        created_count = 0
        updated_count = 0
        for product in products:
            for language_index, (language, comments) in enumerate(
                SAMPLE_REVIEWS.items()
            ):
                # Vary ratings deterministically so rerunning the command is stable.
                rating = (product.pk + language_index - 1) % 5 + 1
                _, created = ProductReview.objects.update_or_create(
                    product=product,
                    user=reviewers[language],
                    defaults={
                        'rating': rating,
                        'comment': comments[product.pk % len(comments)],
                        'is_sample': True,
                    },
                )
                if created:
                    created_count += 1
                else:
                    updated_count += 1

        self.stdout.write(self.style.SUCCESS(
            f'Added {created_count} sample reviews and refreshed '
            f'{updated_count} existing sample reviews across '
            f'{products.count()} products.'
        ))
