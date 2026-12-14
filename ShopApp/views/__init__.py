"""Re-export view functions to keep the ShopApp.views import path stable."""

from .pages import contact, index
from .accounts import (
    get_address_from_profile,
    get_profile,
    handle_profile_form,
    has_saved_shipping_address,
    profile,
    profile_edit,
    profile_shipping,
    register,
    save_address_to_profile,
    shipping_form,
)
from .cart import (
    cart_add,
    cart_detail,
    cart_json,
    cart_remove,
    cart_set_quantity,
    find_cart_target,
    get_cart_items,
)
from .pc_builder import (
    BUILDER_DEFAULT_SORT,
    BUILDER_SORTS,
    PC_COMPONENT_LABEL_KEYS,
    PC_COMPONENT_SLUGS,
    PC_SLUGS,
    _pc_message,
    check_builder_option,
    check_pc_compatibility,
    differ,
    extract_number,
    get_product_spec,
    get_spec_upper,
    load_selected_products,
    pc_builder,
    power_needed,
    psu_too_weak,
    save_builder,
    save_builder_errors,
)
from .catalog import (
    CATALOG_SORTS,
    get_user_language,
    highlight_match,
    logger,
    parse_price,
    product_detail,
    product_list,
    product_search_ajax,
    remember_recently_viewed,
    requests,
    settings,
    translate_product_review,
    translate_text_with_google,
)
from .comparisons import (
    MAX_COMPARE_PRODUCTS,
    compare_add,
    compare_category,
    compare_clear,
    compare_products,
    compare_remove,
    comparison_redirect,
)
from .checkout import checkout, order_success, place_order