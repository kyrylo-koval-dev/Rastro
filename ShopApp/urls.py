
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from . import views
from .forms import RastroAuthenticationForm


urlpatterns = [
    path('', views.index, name='home'),
    path('contact/', views.contact, name='contact'),
    path('register/', views.register, name='register'),

    path(
        'login/',
        LoginView.as_view(
            template_name='ShopApp/login.html',
            authentication_form=RastroAuthenticationForm,
        ),
        name='login',
    ),
    path('logout/', LogoutView.as_view(), name='logout'),

    path('profile/', views.profile, name='profile'),
    path('profile/edit/', views.profile_edit, name='profile_edit'),
    path('profile/shipping/', views.profile_shipping, name='profile_shipping'),

    path('products/', views.product_list, name='product_list'),
    path('products/<int:pk>/', views.product_detail, name='product_detail'),

    path('compare/', views.compare_products, name='compare_products'),
    path(
        'compare/<slug:category_slug>/',
        views.compare_category,
        name='compare_category',
    ),
    path(
        'compare/add/<int:product_id>/',
        views.compare_add,
        name='compare_add',
    ),
    path(
        'compare/remove/<int:product_id>/',
        views.compare_remove,
        name='compare_remove',
    ),
    path('compare/clear/', views.compare_clear, name='compare_clear'),

    path(
        'reviews/<int:review_id>/translate/',
        views.translate_product_review,
        name='translate_product_review',
    ),
    path('search/ajax/', views.product_search_ajax, name='product_search_ajax'),

    path('pc-builder/', views.pc_builder, name='pc_builder'),
    path(
        'pc-builder/<slug:step_slug>/',
        views.pc_builder,
        name='pc_builder_step',
    ),

    path('cart/', views.cart_detail, name='cart_detail'),
    path('cart/json/', views.cart_json, name='cart_json'),
    path('cart/add/<int:product_id>/', views.cart_add, name='cart_add'),
    path(
        'cart/set/<str:item_key>/',
        views.cart_set_quantity,
        name='cart_set_quantity',
    ),
    path(
        'cart/remove/<str:item_key>/',
        views.cart_remove,
        name='cart_remove',
    ),

    path('shipping/', views.shipping_form, name='shipping_form'),
    path('checkout/', views.checkout, name='checkout'),
    path(
        'checkout/success/<int:order_id>/',
        views.order_success,
        name='order_success',
    ),
]
