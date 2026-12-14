from decimal import Decimal, InvalidOperation
import hashlib
import html
import logging
import re

import requests
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.cache import patch_cache_control, patch_vary_headers
from django.utils.html import escape
from django.views.decorators.http import require_POST

from ..comparison import get_comparison_ids
from ..context_processors import get_category_name, get_translation
from ..forms import ProductReviewForm
from ..models import Category, Product, ProductReview

logger = logging.getLogger('ShopApp.views')


def highlight_match(text, query):
    safe_text = str(escape(text))
    if not query:
        return safe_text
    # Escape the source before adding markup so product text cannot inject HTML.
    pattern = re.compile(re.escape(query), re.IGNORECASE)
    return pattern.sub(lambda m: f'<mark>{escape(m.group(0))}</mark>', safe_text)


def product_search_ajax(request):
    q = request.GET.get('q', '').strip()
    if len(q) < 2:
        return JsonResponse({'results': []})

    products = (
        Product.objects.filter(is_available=True, stock__gt=0)
        .filter(Q(name__icontains=q) | Q(description__icontains=q))[:8]
    )
    results = [
        {
            'id': p.id,
            'name': p.name,
            'highlighted_name': highlight_match(p.name, q),
            'price': str(p.price),
            'url': f'/products/{p.id}/',
        }
        for p in products
    ]
    return JsonResponse({'results': results})


def parse_price(raw_value):
    if not raw_value:
        return None
    try:
        value = Decimal(raw_value)
    except (InvalidOperation, ValueError):
        return None
    if not value.is_finite() or value < 0:
        return None
    return value


CATALOG_SORTS = {
    'price_asc': ('price', 'name'),
    'price_desc': ('-price', 'name'),
    'name_asc': ('name',),
    'name_desc': ('-name',),
    'featured': ('-is_featured', 'name'),
}


def product_list(request):
    products_qs = (
        Product.objects.filter(is_available=True)
        .select_related('category')
        .annotate(average_rating=Avg('reviews__rating'), rating_count=Count('reviews'))
    )

    categories = Category.objects.filter(
        parent__isnull=True).prefetch_related('children').order_by('name')
    for category in categories:
        category.localized_name = get_category_name(request, category)
        for child in category.children.all():
            child.localized_name = get_category_name(request, child)

    category_slug = request.GET.get('category', '').strip()
    selected_category = None
    if category_slug:
        selected_category = Category.objects.filter(slug=category_slug).first()
        if selected_category:
            selected_category.localized_name = get_category_name(
                request, selected_category)
            category_ids = [selected_category.pk] + \
                [c.pk for c in selected_category.children.all()]
            products_qs = products_qs.filter(category_id__in=category_ids)
        else:
            category_slug = ''

    q = request.GET.get('q', '').strip()
    if q:
        products_qs = products_qs.filter(name__icontains=q)

    min_price = request.GET.get('min_price', '').strip()
    max_price = request.GET.get('max_price', '').strip()
    min_value = parse_price(min_price)
    max_value = parse_price(max_price)
    if min_value is not None:
        products_qs = products_qs.filter(price__gte=min_value)
    else:
        min_price = ''
    if max_value is not None:
        products_qs = products_qs.filter(price__lte=max_value)
    else:
        max_price = ''

    in_stock = request.GET.get('in_stock') == '1'
    featured = request.GET.get('featured') == '1'
    if in_stock:
        products_qs = products_qs.filter(stock__gt=0)
    if featured:
        products_qs = products_qs.filter(is_featured=True)

    sort = request.GET.get('sort', 'featured')
    if sort not in CATALOG_SORTS:
        sort = 'featured'
    products_qs = products_qs.order_by(*CATALOG_SORTS[sort])

    products_count = products_qs.count()
    page_obj = Paginator(products_qs, 12).get_page(request.GET.get('page'))

    for product in page_obj.object_list:
        product.localized_view_label = get_translation(
            request, 'view_product').format(product=product.name)
        if product.category_id:
            product.category.localized_name = get_category_name(
                request, product.category)

    products_range_label = ''
    if products_count:
        products_range_label = get_translation(request, 'products_range').format(
            start=page_obj.start_index(),
            end=page_obj.end_index(),
            total=products_count,
        )

    context = {
        'products': page_obj.object_list,
        'page_obj': page_obj,
        'products_count': products_count,
        'products_range_label': products_range_label,
        'products_count_label': get_translation(request, 'products_count').format(total=products_count),
        'page_label': get_translation(request, 'page_of').format(
            page=page_obj.number,
            pages=page_obj.paginator.num_pages,
        ),
        'comparison_ids': get_comparison_ids(request),
        'categories': categories,
        'selected_category': selected_category,
        'category_slug': category_slug,
        'q': q,
        'sort': sort,
        'min_price': min_price,
        'max_price': max_price,
        'in_stock': in_stock,
        'featured': featured,
    }
    response = render(request, 'ShopApp/product_list.html', context)
    patch_vary_headers(response, ('Cookie',))
    patch_cache_control(response, max_age=120, no_cache=True)
    return response


def remember_recently_viewed(request, product):
    viewed = request.session.get('recently_viewed', [])
    if product.pk in viewed:
        viewed.remove(product.pk)
    viewed.insert(0, product.pk)
    request.session['recently_viewed'] = viewed[:10]
    request.session.modified = True


def product_detail(request, pk):
    product = get_object_or_404(Product, pk=pk)

    existing_review = None
    if request.user.is_authenticated:
        existing_review = product.reviews.filter(user=request.user).first()

    if request.method == 'POST':
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())

        review_form = ProductReviewForm(request.POST, instance=existing_review)
        if review_form.is_valid():
            ProductReview.objects.update_or_create(
                product=product,
                user=request.user,
                defaults=review_form.cleaned_data,
            )
            messages.success(request, get_translation(request, 'review_saved'))
            return redirect(f'{reverse("product_detail", args=[pk])}#reviews')
    else:
        review_form = ProductReviewForm(instance=existing_review)

    remember_recently_viewed(request, product)

    review_data = product.reviews.aggregate(
        average_rating=Avg('rating'),
        review_count=Count('id'),
    )
    return render(request, 'ShopApp/product_detail.html', {
        'product': product,
        'localized_category': get_category_name(request, product.category),
        'comparison_ids': get_comparison_ids(request),
        'reviews': product.reviews.select_related('user').all(),
        'average_rating': review_data['average_rating'],
        'review_count': review_data['review_count'],
        'review_form': review_form,
        'existing_review': existing_review,
        'translation_available': bool(settings.GOOGLE_TRANSLATE_API_KEY),
    })


def get_user_language(request):
    language = (getattr(request, 'LANGUAGE_CODE', None)
                or settings.LANGUAGE_CODE).split('-')[0]
    if language not in dict(settings.LANGUAGES):
        language = settings.LANGUAGE_CODE.split('-')[0]
    return language


def translate_text_with_google(text, target_language):
    response = requests.post(
        'https://translation.googleapis.com/language/translate/v2',
        params={'key': settings.GOOGLE_TRANSLATE_API_KEY},
        json={'q': text, 'target': target_language, 'format': 'text'},
        timeout=(3, 15),
    )
    response.raise_for_status()
    translated = response.json()['data']['translations'][0]['translatedText']
    if not isinstance(translated, str) or not translated.strip():
        raise ValueError('Google returned an empty translation.')
    # The API may HTML-escape translated text even when plain text is requested.
    return html.unescape(translated)


@require_POST
def translate_product_review(request, review_id):
    review = get_object_or_404(ProductReview, pk=review_id)
    target_language = get_user_language(request)

    if not settings.GOOGLE_TRANSLATE_API_KEY:
        return JsonResponse({'error': get_translation(request, 'translation_unavailable')}, status=503)

    digest = hashlib.sha256(
        f'{target_language}\0{review.comment}'.encode('utf-8')).hexdigest()
    # Include both language and source text so edits never reuse stale translations.
    cache_key = f'product-review-translation:{digest}'

    translated_text = cache.get(cache_key)
    if translated_text is None:
        try:
            translated_text = translate_text_with_google(
                review.comment, target_language)
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
            logger.exception(
                'Google translation failed for product review %s.', review.pk)
            return JsonResponse({'error': get_translation(request, 'translation_failed')}, status=502)
        cache.set(cache_key, translated_text, timeout=60 * 60 * 24 * 30)

    return JsonResponse({'translated_text': translated_text})
