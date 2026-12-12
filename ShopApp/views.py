from decimal import Decimal
import re

from django.contrib import messages
from django.contrib.auth import login, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.html import escape
from django.utils.cache import patch_cache_control, patch_vary_headers
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .cart import SessionCart
from .comparison import (
    build_comparison_row,
    get_comparison_groups,
    get_comparison_ids,
)
from .context_processors import (
    TRANSLATIONS,
    get_category_name,
    get_translation,
)
from .forms import (
    ProfileShippingAddressForm,
    RegistrationForm,
    ShippingAddressForm,
    UserProfileForm,
)
from .models import (
    Category,
    Order,
    OrderItem,
    Product,
    ShippingAddress,
    UserProfile,
)

MAX_COMPARE_PRODUCTS = 4


def contact(request):
    return render(request, 'ShopApp/contact.html')


def comparison_redirect(request):
    next_url = request.POST.get('next', '')
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect('compare_products')


PC_COMPONENT_SLUGS = (
    ('cpu', 'Processor'),
    ('motherboard', 'Motherboard'),
    ('ram', 'Memory'),
    ('gpu', 'Graphics Card'),
    ('storage', 'Storage'),
    ('psu', 'Power Supply'),
    ('case', 'Case'),
)

PC_COMPONENT_LABEL_KEYS = {
    'cpu': 'pc_step_processor',
    'motherboard': 'pc_step_motherboard',
    'ram': 'pc_step_memory',
    'gpu': 'pc_step_graphics',
    'storage': 'pc_step_storage',
    'psu': 'pc_step_power_supply',
    'case': 'pc_step_case',
}


def _pc_message(request, key, **values):
    template = (
        get_translation(request, key)
        if request is not None
        else TRANSLATIONS['en'][key]
    )
    return template.format(**values)


def get_product_spec(product, spec_name):
    # Read a named specification from the separate ProductSpec records.
    spec = product.specs.filter(name__iexact=spec_name).first()
    return spec.value.strip() if spec else ''


def extract_number(value):
    # Extract the first numeric value used by wattage, TDP, and capacity checks.
    match = re.search(r'(\d+(?:\.\d+)?)', value or '')
    return Decimal(match.group(1)) if match else None


def check_pc_compatibility(selected, request=None):
    # Verify the most important physical and electrical relationships.
    errors = []

    cpu = selected.get('cpu')
    motherboard = selected.get('motherboard')
    ram = selected.get('ram')
    gpu = selected.get('gpu')
    psu = selected.get('psu')
    case = selected.get('case')

    if cpu and motherboard:
        cpu_socket = get_product_spec(cpu, 'Socket').upper()
        board_socket = get_product_spec(motherboard, 'Socket').upper()
        if cpu_socket and board_socket and cpu_socket != board_socket:
            errors.append(
                _pc_message(
                    request,
                    'pc_cpu_socket_error',
                    cpu_socket=cpu_socket,
                    board_socket=board_socket,
                )
            )

    if motherboard and ram:
        board_memory = get_product_spec(motherboard, 'Memory Type').upper()
        ram_memory = get_product_spec(ram, 'Memory Type').upper()
        if board_memory and ram_memory and board_memory != ram_memory:
            errors.append(
                _pc_message(
                    request,
                    'pc_memory_type_error',
                    ram_memory=ram_memory,
                    board_memory=board_memory,
                )
            )

    if psu:
        psu_wattage = extract_number(get_product_spec(psu, 'Wattage'))
        estimated_draw = Decimal('100')
        if cpu:
            cpu_tdp = extract_number(get_product_spec(cpu, 'TDP'))
            if cpu_tdp:
                estimated_draw += cpu_tdp
        if gpu:
            gpu_tdp = extract_number(get_product_spec(gpu, 'TDP'))
            if gpu_tdp:
                estimated_draw += gpu_tdp
        if psu_wattage and estimated_draw * Decimal('1.20') > psu_wattage:
            errors.append(
                _pc_message(
                    request,
                    'pc_power_error',
                    estimated_draw=f'{estimated_draw:.0f}',
                    psu_wattage=f'{psu_wattage:.0f}',
                )
            )

    if case and gpu:
        gpu_length = extract_number(get_product_spec(gpu, 'Length'))
        case_length = extract_number(get_product_spec(case, 'GPU Length'))
        if gpu_length and case_length and gpu_length > case_length:
            errors.append(
                _pc_message(
                    request,
                    'pc_gpu_clearance_error',
                    gpu_length=f'{gpu_length:.0f}',
                    case_length=f'{case_length:.0f}',
                )
            )

    return errors


def check_builder_option(step_slug, candidate, selected, request=None):
    # Explain why a candidate component should not be selectable at the current step.
    errors = []

    if step_slug == 'cpu' and selected.get('motherboard'):
        cpu_socket = get_product_spec(candidate, 'Socket').upper()
        board_socket = get_product_spec(selected['motherboard'], 'Socket').upper()
        if cpu_socket and board_socket and cpu_socket != board_socket:
            errors.append(
                _pc_message(
                    request,
                    'pc_socket_error',
                    socket=cpu_socket,
                    other_socket=board_socket,
                )
            )

        cpu_memory = get_product_spec(candidate, 'Memory Type').upper()
        board_memory = get_product_spec(selected['motherboard'], 'Memory Type').upper()
        if cpu_memory and board_memory and cpu_memory != board_memory:
            errors.append(
                _pc_message(
                    request,
                    'pc_cpu_memory_error',
                    memory_type=cpu_memory,
                )
            )

    if step_slug == 'motherboard' and selected.get('cpu'):
        board_socket = get_product_spec(candidate, 'Socket').upper()
        cpu_socket = get_product_spec(selected['cpu'], 'Socket').upper()
        if board_socket and cpu_socket and board_socket != cpu_socket:
            errors.append(
                _pc_message(
                    request,
                    'pc_board_socket_error',
                    socket=board_socket,
                    cpu_socket=cpu_socket,
                )
            )

    if step_slug == 'ram' and selected.get('motherboard'):
        ram_memory = get_product_spec(candidate, 'Memory Type').upper()
        board_memory = get_product_spec(selected['motherboard'], 'Memory Type').upper()
        if ram_memory and board_memory and ram_memory != board_memory:
            errors.append(
                _pc_message(
                    request,
                    'pc_ram_memory_error',
                    memory_type=ram_memory,
                    board_memory=board_memory,
                )
            )

    if step_slug == 'gpu':
        gpu_length = extract_number(get_product_spec(candidate, 'Length'))
        if selected.get('case'):
            case_length = extract_number(get_product_spec(selected['case'], 'GPU Length'))
            if gpu_length and case_length and gpu_length > case_length:
                errors.append(
                    _pc_message(
                        request,
                        'pc_gpu_length_error',
                        gpu_length=f'{gpu_length:.0f}',
                        case_length=f'{case_length:.0f}',
                    )
                )

    if step_slug == 'psu':
        psu_wattage = extract_number(get_product_spec(candidate, 'Wattage'))
        estimated_draw = Decimal('100')
        if selected.get('cpu'):
            cpu_tdp = extract_number(get_product_spec(selected['cpu'], 'TDP'))
            if cpu_tdp:
                estimated_draw += cpu_tdp
        if selected.get('gpu'):
            gpu_tdp = extract_number(get_product_spec(selected['gpu'], 'TDP'))
            if gpu_tdp:
                estimated_draw += gpu_tdp
        if psu_wattage and estimated_draw * Decimal('1.20') > psu_wattage:
            errors.append(
                _pc_message(
                    request,
                    'pc_psu_capacity_error',
                    estimated_draw=f'{estimated_draw:.0f}',
                )
            )

    if step_slug == 'case' and selected.get('gpu'):
        case_length = extract_number(get_product_spec(candidate, 'GPU Length'))
        gpu_length = extract_number(get_product_spec(selected['gpu'], 'Length'))
        if case_length and gpu_length and case_length < gpu_length:
            errors.append(
                _pc_message(
                    request,
                    'pc_case_clearance_error',
                    case_length=f'{case_length:.0f}',
                    gpu_length=f'{gpu_length:.0f}',
                )
            )

    return errors


# Profile views require authentication because they modify account-owned data.
@login_required
def profile_edit(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if request.method == 'POST':
        form = UserProfileForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            form.save()
            update_session_auth_hash(request, request.user)
            return redirect('profile')
    else:
        form = UserProfileForm(instance=profile)
    return render(request, 'ShopApp/profile_edit.html', {'form': form, 'profile': profile})


def register(request):
    # Register the user, sign them in, and open their profile after success.
    if request.method == 'POST':
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.email = form.cleaned_data['email']
            user.save()
            login(request, user)
            return redirect('profile')
    else:
        form = RegistrationForm()
    return render(request, 'ShopApp/register.html', {'form': form})


@login_required
def profile(request):
    # Reuse or create the one-to-one profile and show the user's order history.
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if request.method == 'POST':
        form = UserProfileForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            form.save()
            update_session_auth_hash(request, request.user)
            return redirect('profile')
    else:
        form = UserProfileForm(instance=profile)

    orders = request.user.orders.prefetch_related(
        'items__product').order_by('-created_at')
    for order in orders:
        order.localized_status = get_translation(
            request,
            f'order_status_{order.status}',
        )
    return render(request, 'ShopApp/profile.html', {
        'profile': profile,
        'form': form,
        'orders': orders,
        'has_saved_shipping_address': has_saved_shipping_address(profile),
    })


def has_saved_shipping_address(profile):
    return all((
        profile.shipping_full_name.strip(),
        profile.shipping_phone.strip(),
        profile.shipping_city.strip(),
        profile.shipping_address.strip(),
    ))


@login_required
def profile_shipping(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if request.method == 'POST':
        form = ProfileShippingAddressForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            return redirect('profile')
    else:
        form = ProfileShippingAddressForm(instance=profile)
    return render(request, 'ShopApp/profile_shipping.html', {
        'form': form,
        'profile': profile,
    })


def cart_add(request, product_id):
    if request.method != 'POST':
        return redirect('product_detail', pk=product_id)
    cart = SessionCart(request)
    product = get_object_or_404(
        Product, id=product_id, is_available=True, stock__gt=0)
    cart.add(product=product, quantity=1)
    return redirect('cart_detail')


@require_POST
def cart_set_quantity(request, item_key):
    cart = SessionCart(request)
    if str(item_key).isdigit():
        product = get_object_or_404(Product, id=int(item_key))
    else:
        product = str(item_key)
    try:
        qty = int(request.POST.get('quantity', 1))
    except (TypeError, ValueError):
        return redirect('cart_detail')
    cart.set_quantity(product, qty)
    return redirect('cart_detail')


@require_POST
def cart_remove(request, item_key):
    cart = SessionCart(request)
    if str(item_key).isdigit():
        product = get_object_or_404(Product, id=int(item_key))
    else:
        product = str(item_key)
    cart.remove(product)
    return redirect('cart_detail')


def shipping_form(request):
    return redirect('profile_shipping')


def cart_detail(request):
    cart = SessionCart(request)
    return render(request, 'ShopApp/cart_detail.html', {'cart': cart})


def cart_json(request):
    # Return cart lines for the right-side drawer without rendering a page.
    cart = SessionCart(request)
    items = []
    for item in cart:
        items.append({
            'key': item['item_key'],
            'name': item['product'].name,
            'quantity': item['quantity'],
            'total': str(item['total_price']),
            'is_build': item['is_build'],
            'components': item.get('components', []),
        })
    return JsonResponse({
        'items': items,
        'count': len(cart),
        'total': str(cart.get_total_price()),
    })


def pc_builder(request, step_slug=None):
    # Store component choices in the session while each wizard step is rendered separately.
    builder = request.session.get('pc_builder', {})
    if not isinstance(builder, dict):
        builder = {}

    valid_slugs = [slug for slug, _ in PC_COMPONENT_SLUGS]
    if step_slug not in valid_slugs and request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'add_to_cart':
            step_slug = valid_slugs[-1]
        elif action == 'clear':
            step_slug = valid_slugs[0]
    if step_slug not in valid_slugs:
        for slug in valid_slugs:
            if slug not in builder:
                return redirect('pc_builder_step', step_slug=slug)
        step_slug = valid_slugs[-1]

    step_index = valid_slugs.index(step_slug)
    step_label = get_translation(
        request,
        PC_COMPONENT_LABEL_KEYS[step_slug],
    )

    selected_for_post = {}
    for slug, _ in PC_COMPONENT_SLUGS:
        selected_id = builder.get(slug)
        if selected_id:
            product = Product.objects.filter(
                pk=selected_id,
                is_available=True,
                stock__gt=0,
            ).select_related('category').prefetch_related('specs').first()
            if product:
                selected_for_post[slug] = product

    if request.method == 'POST':
        action = request.POST.get('action', 'select')

        if action == 'clear':
            builder = {}
            request.session['pc_builder'] = builder
            request.session.pop('pc_builder_errors', None)
            request.session.modified = True
            return redirect('pc_builder_step', step_slug=valid_slugs[0])

        if action == 'remove':
            builder.pop(step_slug, None)
            request.session['pc_builder'] = builder
            request.session.modified = True
            return redirect('pc_builder_step', step_slug=step_slug)

        if action == 'select':
            product_id = request.POST.get('product', '').strip()
            try:
                product = Product.objects.select_related('category').get(
                    pk=int(product_id),
                    category__slug=step_slug,
                    is_available=True,
                    stock__gt=0,
                )
            except (TypeError, ValueError, Product.DoesNotExist):
                product = None

            if product:
                option_errors = check_builder_option(
                    step_slug,
                    product,
                    selected_for_post,
                    request,
                )
                if option_errors:
                    request.session['pc_builder_errors'] = option_errors
                    request.session.modified = True
                    return redirect(
                        'pc_builder_step',
                        step_slug=step_slug,
                    )
                builder[step_slug] = product.pk
                request.session['pc_builder'] = builder
                request.session.modified = True
                if step_index + 1 < len(valid_slugs):
                    return redirect(
                        'pc_builder_step',
                        step_slug=valid_slugs[step_index + 1],
                    )

        if action == 'add_to_cart':
            selected_for_check = {}
            missing = []
            for component_slug, _ in PC_COMPONENT_SLUGS:
                selected_id = builder.get(component_slug)
                product = None
                if selected_id:
                    product = Product.objects.filter(
                        pk=selected_id,
                        is_available=True,
                        stock__gt=0,
                    ).first()
                if product:
                    selected_for_check[component_slug] = product
                else:
                    missing.append(get_translation(
                        request,
                        PC_COMPONENT_LABEL_KEYS[component_slug],
                    ))

            compatibility_errors = check_pc_compatibility(
                selected_for_check,
                request,
            )
            if missing:
                compatibility_errors.insert(
                    0,
                    _pc_message(
                        request,
                        'pc_missing_components',
                        components=', '.join(missing),
                    ),
                )
            if compatibility_errors:
                request.session['pc_builder_errors'] = compatibility_errors
                request.session.modified = True
                return redirect('pc_builder_step', step_slug=valid_slugs[0])

            cart = SessionCart(request)
            cart.add_build(
                name=get_translation(request, 'custom_pc_build'),
                components=list(selected_for_check.values()),
            )
            request.session['pc_builder'] = {}
            request.session.pop('pc_builder_errors', None)
            request.session.modified = True
            return redirect('cart_detail')

    selected = {}
    total = Decimal('0.00')
    for slug, _ in PC_COMPONENT_SLUGS:
        selected_id = builder.get(slug)
        if selected_id:
            product = Product.objects.filter(
                pk=selected_id,
                is_available=True,
                stock__gt=0,
            ).select_related('category').prefetch_related('specs').first()
            if product:
                selected[slug] = product
                total += product.price

    category = Category.objects.filter(slug=step_slug).first()
    products = Product.objects.filter(
        category=category,
        is_available=True,
        stock__gt=0,
    ).select_related('category').prefetch_related('specs') if category else Product.objects.none()

    search = request.GET.get('q', '').strip()
    sort = request.GET.get('sort', 'recommended')
    if isinstance(products, list):
        if search:
            needle = search.lower()
            products = [
                product for product in products
                if needle in product.name.lower()
                or needle in (product.description or '').lower()
            ]
        if sort == 'price_asc':
            products = sorted(products, key=lambda product: (product.price, product.name))
        elif sort == 'price_desc':
            products = sorted(products, key=lambda product: (product.price, product.name), reverse=True)
        elif sort == 'name':
            products = sorted(products, key=lambda product: product.name)
        else:
            products = sorted(
                products,
                key=lambda product: (not product.is_featured, product.name),
            )
    else:
        if search:
            products = products.filter(
                Q(name__icontains=search) | Q(description__icontains=search)
            )
        if sort == 'price_asc':
            products = products.order_by('price', 'name')
        elif sort == 'price_desc':
            products = products.order_by('-price', 'name')
        elif sort == 'name':
            products = products.order_by('name')
        else:
            products = products.order_by('-is_featured', 'name')

    builder_options = []
    for product in products:
        option_errors = check_builder_option(
            step_slug,
            product,
            selected,
            request,
        )
        builder_options.append({
            'product': product,
            'compatible': not option_errors,
            'errors': option_errors,
        })

    compatibility_errors = check_pc_compatibility(selected, request)
    session_errors = request.session.pop('pc_builder_errors', [])
    if session_errors:
        compatibility_errors = session_errors + compatibility_errors

    step_numbers = [
        {
            'index': index + 1,
            'slug': slug,
            'label': get_translation(
                request,
                PC_COMPONENT_LABEL_KEYS[slug],
            ),
            'selected': slug in selected,
            'current': slug == step_slug,
        }
        for index, (slug, label) in enumerate(PC_COMPONENT_SLUGS)
    ]

    previous_slug = valid_slugs[step_index - 1] if step_index > 0 else None
    next_slug = valid_slugs[step_index + 1] if step_index + 1 < len(valid_slugs) else None

    return render(request, 'ShopApp/pc_builder.html', {
        'step_slug': step_slug,
        'step_label': step_label,
        'step_prompt': _pc_message(
            request,
            'pc_step_prompt',
            current=step_index + 1,
            total=len(valid_slugs),
            component=step_label,
        ),
        'search_placeholder': get_translation(
            request,
            'pc_search_component',
        ).format(component=step_label),
        'custom_build_name': get_translation(request, 'custom_pc_build'),
        'step_number': step_index + 1,
        'step_count': len(valid_slugs),
        'step_numbers': step_numbers,
        'previous_slug': previous_slug,
        'next_slug': next_slug,
        'builder_options': builder_options,
        'selected_product': selected.get(step_slug),
        'selected': selected,
        'total': total,
        'search': search,
        'sort': sort,
        'compatibility_errors': compatibility_errors,
        'missing_count': sum(1 for slug, _ in PC_COMPONENT_SLUGS if slug not in selected),
    })


def index(request):
    featured_products = (
        Product.objects.filter(
            is_available=True, stock__gt=0, is_featured=True)
        .select_related('category')
        .order_by('-created_at')[:6]
    )
    return render(request, 'ShopApp/index.html', {'featured_products': featured_products})


def highlight_match(text, query):
    # Escape all text first and mark only the matching search substring.
    safe_text = str(escape(text))
    if not query:
        return safe_text
    pattern = re.compile(re.escape(query), re.IGNORECASE)
    return pattern.sub(lambda m: f'<mark>{escape(m.group(0))}</mark>', safe_text)


def product_search_ajax(request):
    # The live search endpoint returns only available products and a small result set.
    q = request.GET.get('q', '').strip()
    if len(q) < 2:
        return JsonResponse({'results': []})

    products = (
        Product.objects.filter(is_available=True, stock__gt=0)
        .filter(Q(name__icontains=q) | Q(description__icontains=q))[:8]
    )

    results = []
    for p in products:
        results.append({
            'id': p.id,
            'name': p.name,
            'highlighted_name': highlight_match(p.name, q),
            'price': str(p.price),
            'url': f'/products/{p.id}/',
        })

    return JsonResponse({'results': results})


def product_detail(request, pk):
    # Update recently viewed IDs without storing more than ten entries.
    product = get_object_or_404(Product, pk=pk)

    viewed = request.session.get('recently_viewed', [])
    if product.pk in viewed:
        viewed.remove(product.pk)
    viewed.insert(0, product.pk)
    request.session['recently_viewed'] = viewed[:10]
    request.session.modified = True

    comparison_ids = get_comparison_ids(request)
    return render(request, 'ShopApp/product_detail.html', {
        'product': product,
        'localized_category': get_category_name(request, product.category),
        'comparison_ids': comparison_ids,
    })


def compare_products(request):
    groups = get_comparison_groups(request)
    for group in groups:
        group['category_name'] = get_category_name(
            request,
            group['category'],
        )
    comparison_ids = get_comparison_ids(request)
    valid_ids = [
        product.pk
        for group in groups
        for product in group['products']
    ]
    if valid_ids != comparison_ids:
        request.session['product_comparison'] = valid_ids
        request.session.modified = True

    return render(request, 'ShopApp/compare_products.html', {
        'comparison_groups': groups,
    })


def compare_category(request, category_slug):
    category = get_object_or_404(Category, slug=category_slug)
    category.localized_name = get_category_name(request, category)
    groups = get_comparison_groups(request)
    group = next(
        (item for item in groups if item['category'].pk == category.pk),
        None,
    )
    products = group['products'] if group else []
    comparison_rows = [
        build_comparison_row(
            get_translation(request, 'category'),
            [
                get_category_name(request, product.category)
                for product in products
            ],
            category_slug=category.slug,
        ),
        build_comparison_row(
            get_translation(request, 'price'),
            [product.price for product in products],
            category_slug=category.slug,
            rule='lower',
        ),
        build_comparison_row(
            get_translation(request, 'stock'),
            [product.stock for product in products],
            category_slug=category.slug,
            rule='availability',
        ),
    ]

    spec_values = {
        product.pk: {spec.name: spec.value for spec in product.specs.all()}
        for product in products
    }
    spec_names = sorted({
        spec.name
        for product in products
        for spec in product.specs.all()
    }, key=str.casefold)
    comparison_rows.extend(
        build_comparison_row(
            spec_name,
            [
                spec_values[product.pk].get(spec_name, '—')
                for product in products
            ],
            spec_name=spec_name,
            category_slug=category.slug,
        )
        for spec_name in spec_names
    )

    return render(request, 'ShopApp/compare_products.html', {
        'selected_category': category,
        'products': products,
        'comparison_rows': comparison_rows,
        'comparison_limit': MAX_COMPARE_PRODUCTS,
    })


@require_POST
def compare_add(request, product_id):
    product = get_object_or_404(
        Product,
        pk=product_id,
        is_available=True,
    )
    comparison_ids = get_comparison_ids(request)

    if product.pk in comparison_ids:
        messages.info(request, get_translation(request, 'comparison_exists'))
    else:
        groups = get_comparison_groups(request)
        category_group = next(
            (
                group for group in groups
                if group['category'].pk == product.category_id
            ),
            None,
        )
        if category_group and len(category_group['products']) >= MAX_COMPARE_PRODUCTS:
            messages.warning(
                request,
                get_translation(request, 'comparison_limit'),
            )
        else:
            comparison_ids.append(product.pk)
            request.session['product_comparison'] = comparison_ids
            request.session.modified = True
            messages.success(request, get_translation(request, 'comparison_added'))

    return comparison_redirect(request)


@require_POST
def compare_remove(request, product_id):
    comparison_ids = get_comparison_ids(request)
    request.session['product_comparison'] = [
        item_id for item_id in comparison_ids
        if item_id != product_id
    ]
    request.session.modified = True
    return comparison_redirect(request)


@require_POST
def compare_clear(request):
    request.session.pop('product_comparison', None)
    request.session.modified = True
    return comparison_redirect(request)


def parse_price(raw_value):
    # Invalid or negative price filter values are ignored by the catalog view.
    if not raw_value:
        return None
    try:
        val = Decimal(raw_value)
    except Exception:
        return None
    if val < 0:
        return None
    return val


def product_list(request):
    # Build the catalog query, then apply category, text, price, stock, and sort filters.
    products_qs = Product.objects.filter(
        is_available=True).select_related('category')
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
                request,
                selected_category,
            )
            cat_ids = [selected_category.pk]
            for child in selected_category.children.all():
                cat_ids.append(child.pk)
            products_qs = products_qs.filter(category_id__in=cat_ids)
        else:
            category_slug = ''

    q = request.GET.get('q', '').strip()
    if q:
        products_qs = products_qs.filter(name__icontains=q)

    min_price_raw = request.GET.get('min_price', '').strip()
    max_price_raw = request.GET.get('max_price', '').strip()

    min_val = parse_price(min_price_raw)
    max_val = parse_price(max_price_raw)

    if min_val is not None:
        products_qs = products_qs.filter(price__gte=min_val)
        min_price = min_price_raw
    else:
        min_price = ''

    if max_val is not None:
        products_qs = products_qs.filter(price__lte=max_val)
        max_price = max_price_raw
    else:
        max_price = ''

    in_stock = request.GET.get('in_stock') == '1'
    featured = request.GET.get('featured') == '1'

    if in_stock:
        products_qs = products_qs.filter(stock__gt=0)
    if featured:
        products_qs = products_qs.filter(is_featured=True)

    sort = request.GET.get('sort', 'featured')
    if sort == 'price_asc':
        products_qs = products_qs.order_by('price', 'name')
    elif sort == 'price_desc':
        products_qs = products_qs.order_by('-price', 'name')
    elif sort == 'name_asc':
        products_qs = products_qs.order_by('name')
    elif sort == 'name_desc':
        products_qs = products_qs.order_by('-name')
    else:
        sort = 'featured'
        products_qs = products_qs.order_by('-is_featured', 'name')

    products_count = products_qs.count()
    paginator = Paginator(products_qs, 12)
    page_obj = paginator.get_page(request.GET.get('page'))
    for product in page_obj.object_list:
        product.localized_view_label = get_translation(
            request,
            'view_product',
        ).format(product=product.name)
        if product.category_id:
            product.category.localized_name = get_category_name(
                request,
                product.category,
            )

    context = {
        'products': page_obj.object_list,
        'page_obj': page_obj,
        'products_count': products_count,
        'products_range_label': get_translation(
            request,
            'products_range',
        ).format(
            start=page_obj.start_index(),
            end=page_obj.end_index(),
            total=products_count,
        ) if products_count else '',
        'products_count_label': get_translation(
            request,
            'products_count',
        ).format(total=products_count),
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


def get_cart_items(request):
    # Convert session cart entries into current product and subtotal records.
    cart = request.session.get('cart', {})
    if not cart:
        return [], Decimal('0.00')

    item_quantities = {}
    total_price = Decimal('0.00')

    for key, raw_item in cart.items():
        if isinstance(raw_item, dict) and raw_item.get('type') == 'pc_build':
            build_quantity = int(raw_item.get('quantity', 1))
            for component in raw_item.get('components', []):
                try:
                    pid = int(component['id'])
                except (KeyError, TypeError, ValueError):
                    continue
                product = Product.objects.filter(
                    pk=pid,
                    is_available=True,
                ).first()
                if not product:
                    continue
                quantity = build_quantity
                item_quantities[pid] = item_quantities.get(pid, 0) + quantity
                total_price = total_price + product.price * quantity
            continue

        try:
            pid = int(key)
            if isinstance(raw_item, dict):
                qty = int(raw_item.get('quantity', 0))
            else:
                qty = int(raw_item)
        except (TypeError, ValueError):
            continue

        if qty < 1:
            continue

        product = Product.objects.filter(pk=pid, is_available=True).first()
        if not product:
            continue

        subtotal = product.price * qty
        total_price = total_price + subtotal
        item_quantities[pid] = item_quantities.get(pid, 0) + qty

    items = []
    for pid, quantity in item_quantities.items():
        product = Product.objects.filter(pk=pid, is_available=True).first()
        if product:
            items.append({
                'product': product,
                'quantity': quantity,
                'subtotal': product.price * quantity,
            })

    return items, total_price


def checkout(request):
    # Reuse a complete profile address but require an explicit order confirmation.
    items, total_price = get_cart_items(request)
    if not items:
        return redirect('cart_detail')

    profile = None
    has_saved_address = False
    if request.user.is_authenticated:
        profile, _ = UserProfile.objects.get_or_create(user=request.user)
        has_saved_address = has_saved_shipping_address(profile)

    form = None
    checkout_error = None
    if request.method == 'POST':
        if has_saved_address:
            address_data = {
                'full_name': profile.shipping_full_name,
                'phone': profile.shipping_phone,
                'city': profile.shipping_city,
                'postal_code': profile.shipping_postal_code,
                'address': profile.shipping_address,
            }
            address_is_valid = True
        else:
            form = ShippingAddressForm(request.POST)
            address_is_valid = form.is_valid()

        if address_is_valid:
            stock_ok = True
            with transaction.atomic():
                for item in items:
                    product = Product.objects.select_for_update().filter(
                        pk=item['product'].pk,
                        is_available=True,
                    ).first()
                    if not product or product.stock < item['quantity']:
                        stock_ok = False
                        break

                if stock_ok:
                    order_user = request.user if request.user.is_authenticated else None
                    order = Order.objects.create(
                        user=order_user,
                        total_price=total_price,
                        status='awaiting_payment',
                    )

                    for item in items:
                        product = Product.objects.select_for_update().get(
                            pk=item['product'].pk)
                        product.stock = product.stock - item['quantity']
                        product.save(update_fields=['stock'])

                        OrderItem.objects.create(
                            order=order,
                            product=product,
                            quantity=item['quantity'],
                            price=product.price,
                        )

                    if not has_saved_address:
                        address_data = form.cleaned_data
                        if profile:
                            profile.shipping_full_name = address_data['full_name']
                            profile.shipping_phone = address_data['phone']
                            profile.shipping_city = address_data['city']
                            profile.shipping_postal_code = address_data['postal_code']
                            profile.shipping_address = address_data['address']
                            profile.save(update_fields=[
                                'shipping_full_name',
                                'shipping_phone',
                                'shipping_city',
                                'shipping_postal_code',
                                'shipping_address',
                            ])

                    ShippingAddress.objects.create(
                        order=order,
                        full_name=address_data['full_name'],
                        phone=address_data['phone'],
                        city=address_data['city'],
                        postal_code=address_data['postal_code'],
                        address=address_data['address'],
                    )

            if stock_ok:
                request.session['cart'] = {}
                order_ids = request.session.get('successful_order_ids', [])
                order_ids.append(order.pk)
                request.session['successful_order_ids'] = order_ids[-10:]
                request.session.modified = True
                return redirect('order_success', order_id=order.pk)

            checkout_error = get_translation(request, 'checkout_stock_error')
            if form:
                form.add_error(None, checkout_error)
    else:
        if not has_saved_address:
            initial = {}
            if profile:
                initial = {
                    'full_name': profile.shipping_full_name,
                    'phone': profile.shipping_phone,
                    'city': profile.shipping_city,
                    'postal_code': profile.shipping_postal_code,
                    'address': profile.shipping_address,
                }
            form = ShippingAddressForm(initial=initial)

    return render(request, 'ShopApp/checkout.html', {
        'cart_items': items,
        'total_price': total_price,
        'form': form,
        'has_saved_address': has_saved_address,
        'saved_address': profile if has_saved_address else None,
        'checkout_error': checkout_error,
    })


def order_success(request, order_id):
    if request.user.is_authenticated:
        order = get_object_or_404(Order, pk=order_id, user=request.user)
    else:
        order_ids = request.session.get('successful_order_ids', [])
        if order_id not in order_ids:
            return redirect('cart_detail')
        order = get_object_or_404(Order, pk=order_id)
    return render(request, 'ShopApp/order_success.html', {
        'order': order,
        'order_success_message': get_translation(
            request,
            'order_success_message',
        ).format(
            order_id=order.pk,
            total=order.total_price,
        ),
    })
