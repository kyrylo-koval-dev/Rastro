from decimal import Decimal
import re

from django.db.models import Q
from django.shortcuts import redirect, render

from ..cart import SessionCart
from ..context_processors import TRANSLATIONS, get_translation
from ..models import Product


PC_COMPONENT_SLUGS = (
    ('cpu', 'Processor'),
    ('motherboard', 'Motherboard'),
    ('ram', 'Memory'),
    ('gpu', 'Graphics Card'),
    ('storage', 'Storage'),
    ('psu', 'Power Supply'),
    ('case', 'Case'),
)


PC_SLUGS = [slug for slug, _ in PC_COMPONENT_SLUGS]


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
    if request is not None:
        template = get_translation(request, key)
    else:
        template = TRANSLATIONS['en'][key]
    return template.format(**values)


def get_product_spec(product, spec_name):
    spec = product.specs.filter(name__iexact=spec_name).first()
    return spec.value.strip() if spec else ''


def get_spec_upper(product, spec_name):
    return get_product_spec(product, spec_name).upper()


def extract_number(value):
    match = re.search(r'(\d+(?:\.\d+)?)', value or '')
    return Decimal(match.group(1)) if match else None


def differ(a, b):
    return bool(a) and bool(b) and a != b


def power_needed(cpu=None, gpu=None):
    total = Decimal('100')
    for part in (cpu, gpu):
        if part:
            tdp = extract_number(get_product_spec(part, 'TDP'))
            if tdp:
                total += tdp
    return total


def psu_too_weak(psu_wattage, power):
    # Reserve 20% capacity above the estimated CPU and GPU draw.
    return bool(psu_wattage) and power * Decimal('1.20') > psu_wattage


def check_pc_compatibility(selected, request=None):
    """Return compatibility errors for the complete build."""
    errors = []
    cpu = selected.get('cpu')
    motherboard = selected.get('motherboard')
    ram = selected.get('ram')
    gpu = selected.get('gpu')
    psu = selected.get('psu')
    case = selected.get('case')

    if cpu and motherboard:
        cpu_socket = get_spec_upper(cpu, 'Socket')
        board_socket = get_spec_upper(motherboard, 'Socket')
        if differ(cpu_socket, board_socket):
            errors.append(_pc_message(
                request, 'pc_cpu_socket_error',
                cpu_socket=cpu_socket, board_socket=board_socket,
            ))

    if motherboard and ram:
        board_memory = get_spec_upper(motherboard, 'Memory Type')
        ram_memory = get_spec_upper(ram, 'Memory Type')
        if differ(board_memory, ram_memory):
            errors.append(_pc_message(
                request, 'pc_memory_type_error',
                ram_memory=ram_memory, board_memory=board_memory,
            ))

    if psu:
        psu_wattage = extract_number(get_product_spec(psu, 'Wattage'))
        draw = power_needed(cpu, gpu)
        if psu_too_weak(psu_wattage, draw):
            errors.append(_pc_message(
                request, 'pc_power_error',
                estimated_draw=f'{draw:.0f}', psu_wattage=f'{psu_wattage:.0f}',
            ))

    if case and gpu:
        gpu_length = extract_number(get_product_spec(gpu, 'Length'))
        case_length = extract_number(get_product_spec(case, 'GPU Length'))
        if gpu_length and case_length and gpu_length > case_length:
            errors.append(_pc_message(
                request, 'pc_gpu_clearance_error',
                gpu_length=f'{gpu_length:.0f}', case_length=f'{case_length:.0f}',
            ))

    return errors


def check_builder_option(step_slug, candidate, selected, request=None):
    """
    Return reasons why a candidate is incompatible with the current selections.
    """
    errors = []

    if step_slug == 'cpu' and selected.get('motherboard'):
        board = selected['motherboard']
        cpu_socket = get_spec_upper(candidate, 'Socket')
        board_socket = get_spec_upper(board, 'Socket')
        if differ(cpu_socket, board_socket):
            errors.append(_pc_message(
                request, 'pc_socket_error',
                socket=cpu_socket, other_socket=board_socket,
            ))
        cpu_memory = get_spec_upper(candidate, 'Memory Type')
        board_memory = get_spec_upper(board, 'Memory Type')
        if differ(cpu_memory, board_memory):
            errors.append(_pc_message(
                request, 'pc_cpu_memory_error', memory_type=cpu_memory))

    if step_slug == 'motherboard' and selected.get('cpu'):
        board_socket = get_spec_upper(candidate, 'Socket')
        cpu_socket = get_spec_upper(selected['cpu'], 'Socket')
        if differ(board_socket, cpu_socket):
            errors.append(_pc_message(
                request, 'pc_board_socket_error',
                socket=board_socket, cpu_socket=cpu_socket,
            ))

    if step_slug == 'ram' and selected.get('motherboard'):
        ram_memory = get_spec_upper(candidate, 'Memory Type')
        board_memory = get_spec_upper(selected['motherboard'], 'Memory Type')
        if differ(ram_memory, board_memory):
            errors.append(_pc_message(
                request, 'pc_ram_memory_error',
                memory_type=ram_memory, board_memory=board_memory,
            ))

    if step_slug == 'gpu' and selected.get('case'):
        gpu_length = extract_number(get_product_spec(candidate, 'Length'))
        case_length = extract_number(
            get_product_spec(selected['case'], 'GPU Length'))
        if gpu_length and case_length and gpu_length > case_length:
            errors.append(_pc_message(
                request, 'pc_gpu_length_error',
                gpu_length=f'{gpu_length:.0f}', case_length=f'{case_length:.0f}',
            ))

    if step_slug == 'psu':
        psu_wattage = extract_number(get_product_spec(candidate, 'Wattage'))
        draw = power_needed(selected.get('cpu'), selected.get('gpu'))
        if psu_too_weak(psu_wattage, draw):
            errors.append(_pc_message(
                request, 'pc_psu_capacity_error', estimated_draw=f'{draw:.0f}',
            ))

    if step_slug == 'case' and selected.get('gpu'):
        case_length = extract_number(get_product_spec(candidate, 'GPU Length'))
        gpu_length = extract_number(
            get_product_spec(selected['gpu'], 'Length'))
        if case_length and gpu_length and case_length < gpu_length:
            errors.append(_pc_message(
                request, 'pc_case_clearance_error',
                case_length=f'{case_length:.0f}', gpu_length=f'{gpu_length:.0f}',
            ))

    return errors


BUILDER_SORTS = {
    'price_asc': ('price', 'name'),
    'price_desc': ('-price', 'name'),
    'name': ('name',),
}


BUILDER_DEFAULT_SORT = ('-is_featured', 'name')


def load_selected_products(builder):
    selected = {}
    for slug in PC_SLUGS:
        product_id = builder.get(slug)
        if not product_id:
            continue
        product = (
            Product.objects.filter(
                pk=product_id, is_available=True, stock__gt=0)
            .select_related('category')
            .prefetch_related('specs')
            .first()
        )
        if product:
            selected[slug] = product
    return selected


def save_builder(request, builder):
    request.session['pc_builder'] = builder
    request.session.modified = True


def save_builder_errors(request, errors):
    request.session['pc_builder_errors'] = errors
    request.session.modified = True


def pc_builder(request, step_slug=None):
    builder = request.session.get('pc_builder', {})
    if not isinstance(builder, dict):
        builder = {}

    if step_slug not in PC_SLUGS and request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'add_to_cart':
            step_slug = PC_SLUGS[-1]
        elif action == 'clear':
            step_slug = PC_SLUGS[0]

    if step_slug not in PC_SLUGS:
        for slug in PC_SLUGS:
            if slug not in builder:
                return redirect('pc_builder_step', step_slug=slug)
        step_slug = PC_SLUGS[-1]

    step_index = PC_SLUGS.index(step_slug)
    step_label = get_translation(request, PC_COMPONENT_LABEL_KEYS[step_slug])

    if request.method == 'POST':
        action = request.POST.get('action', 'select')

        if action == 'clear':
            save_builder(request, {})
            request.session.pop('pc_builder_errors', None)
            return redirect('pc_builder_step', step_slug=PC_SLUGS[0])

        if action == 'remove':
            builder.pop(step_slug, None)
            save_builder(request, builder)
            return redirect('pc_builder_step', step_slug=step_slug)

        if action == 'select':
            try:
                product = Product.objects.select_related('category').get(
                    pk=int(request.POST.get('product', '').strip()),
                    category__slug=step_slug,
                    is_available=True,
                    stock__gt=0,
                )
            except (TypeError, ValueError, Product.DoesNotExist):
                product = None

            if product:
                already_selected = load_selected_products(builder)
                problems = check_builder_option(
                    step_slug, product, already_selected, request)
                if problems:
                    save_builder_errors(request, problems)
                    return redirect('pc_builder_step', step_slug=step_slug)

                builder[step_slug] = product.pk
                save_builder(request, builder)
                if step_index + 1 < len(PC_SLUGS):
                    return redirect('pc_builder_step', step_slug=PC_SLUGS[step_index + 1])

        elif action == 'add_to_cart':
            chosen = load_selected_products(builder)
            missing = [
                get_translation(request, PC_COMPONENT_LABEL_KEYS[slug])
                for slug in PC_SLUGS if slug not in chosen
            ]
            problems = check_pc_compatibility(chosen, request)
            if missing:
                problems.insert(0, _pc_message(
                    request, 'pc_missing_components', components=', '.join(missing),
                ))
            if problems:
                save_builder_errors(request, problems)
                return redirect('pc_builder_step', step_slug=PC_SLUGS[0])

            SessionCart(request).add_build(
                name=get_translation(request, 'custom_pc_build'),
                components=list(chosen.values()),
            )
            save_builder(request, {})
            request.session.pop('pc_builder_errors', None)
            return redirect('cart_detail')

    selected = load_selected_products(builder)
    total = sum((product.price for product in selected.values()),
                Decimal('0.00'))

    products = (
        Product.objects.filter(category__slug=step_slug,
                               is_available=True, stock__gt=0)
        .select_related('category')
        .prefetch_related('specs')
    )

    search = request.GET.get('q', '').strip()
    if search:
        products = products.filter(
            Q(name__icontains=search) | Q(description__icontains=search))

    sort = request.GET.get('sort', 'recommended')
    products = products.order_by(
        *BUILDER_SORTS.get(sort, BUILDER_DEFAULT_SORT))

    builder_options = []
    for product in products:
        problems = check_builder_option(step_slug, product, selected, request)
        builder_options.append({
            'product': product,
            'compatible': not problems,
            'errors': problems,
        })

    compatibility_errors = check_pc_compatibility(selected, request)
    saved_errors = request.session.pop('pc_builder_errors', [])
    if saved_errors:
        compatibility_errors = saved_errors + compatibility_errors

    step_numbers = [
        {
            'index': index + 1,
            'slug': slug,
            'label': get_translation(request, PC_COMPONENT_LABEL_KEYS[slug]),
            'selected': slug in selected,
            'current': slug == step_slug,
        }
        for index, slug in enumerate(PC_SLUGS)
    ]

    return render(request, 'ShopApp/pc_builder.html', {
        'step_slug': step_slug,
        'step_label': step_label,
        'step_prompt': _pc_message(
            request, 'pc_step_prompt',
            current=step_index + 1, total=len(PC_SLUGS), component=step_label,
        ),
        'search_placeholder': get_translation(request, 'pc_search_component').format(component=step_label),
        'custom_build_name': get_translation(request, 'custom_pc_build'),
        'step_number': step_index + 1,
        'step_count': len(PC_SLUGS),
        'step_numbers': step_numbers,
        'previous_slug': PC_SLUGS[step_index - 1] if step_index > 0 else None,
        'next_slug': PC_SLUGS[step_index + 1] if step_index + 1 < len(PC_SLUGS) else None,
        'builder_options': builder_options,
        'selected_product': selected.get(step_slug),
        'selected': selected,
        'total': total,
        'search': search,
        'sort': sort,
        'compatibility_errors': compatibility_errors,
        'missing_count': len(PC_SLUGS) - len(selected),
    })
